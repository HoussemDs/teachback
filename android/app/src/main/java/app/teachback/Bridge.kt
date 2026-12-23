package app.teachback

import android.content.Context
import android.content.Intent
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.StatFs
import android.media.AudioAttributes
import android.speech.tts.TextToSpeech
import android.speech.tts.Voice
import android.speech.tts.UtteranceProgressListener
import android.webkit.JavascriptInterface
import android.webkit.WebView
import androidx.core.content.FileProvider
import com.chaquo.python.Python
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Locale
import kotlin.concurrent.thread

/** Called by the Python pipeline as each plan section is finished. */
class SectionListener(private val bridge: Bridge) {
    fun section(json: String) { bridge.js("TB.onSection(${q(json)})") }
}

fun q(s: String?): String = JSONObject.quote(s ?: "")

/** Everything the page (assets/ui) can ask the phone to do. Answers go back through window.TB. */
class Bridge(private val act: MainActivity, private val web: WebView) {
    private val prefs = act.getSharedPreferences("tb", Context.MODE_PRIVATE)
    private val py get() = Python.getInstance().getModule("entry")
    @Volatile private var downloading = false
    @Volatile var busy = false  // the model is writing a plan; do not release it
    private var sampleNo = 0
    private var ttsReady = false
    private val tts: TextToSpeech = TextToSpeech(act) { ttsReady = it == TextToSpeech.SUCCESS }.apply {
        setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
        setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String?) {}
            override fun onDone(id: String?) { if (id == "end") js("TB.onSpeakDone()") }
            @Deprecated("old API") override fun onError(id: String?) { js("TB.onSpeakDone()") }
        })
    }

    fun js(code: String) { web.post { web.evaluateJavascript(code, null) } }
    fun shutdown() = tts.shutdown()

    // ---------------------------------------------------------------- storage
    @JavascriptInterface fun get(key: String): String = prefs.getString(key, "") ?: ""
    @JavascriptInterface fun put(key: String, value: String) = prefs.edit().putString(key, value).apply()
    @JavascriptInterface fun setLang(lang: String) = put("lang", lang)

    // ---------------------------------------------------------------- voice
    @JavascriptInterface
    fun speak(text: String, tag: String) {
        if (!ttsReady) { js("TB.onSpeakDone()"); return }
        val loc = Locale.forLanguageTag(tag)
        val ok = tts.isLanguageAvailable(loc)
        if (ok < TextToSpeech.LANG_AVAILABLE) {
            js("TB.onVoiceMissing()"); js("TB.onSpeakDone()")
            runCatching { act.startActivity(Intent("com.android.settings.TTS_SETTINGS").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
            return
        }
        tts.language = loc
        pickVoice(loc)?.let { runCatching { tts.voice = it } }
        tts.setSpeechRate(0.88f)
        tts.setPitch(1.0f)
        // One sentence at a time with a short breath between them; a longer one at a new line.
        val lines = text.split(Regex("\\n+")).map { it.trim() }.filter { it.isNotBlank() }
        val pieces = ArrayList<Pair<String, Int>>()  // sentence, pause after (ms)
        lines.forEach { line ->
            val sents = line.split(Regex("(?<=[.!?:;])\\s+")).filter { it.isNotBlank() }
            sents.forEachIndexed { i, sn -> pieces.add(sn to if (i == sents.lastIndex) 550 else 280) }
        }
        if (pieces.isEmpty()) { js("TB.onSpeakDone()"); return }
        var n = 0
        pieces.forEachIndexed { i, (sn, pause) ->
            val last = i == pieces.lastIndex
            tts.speak(sn, if (i == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD, null, if (last) "end" else "p${n++}")
            if (!last) tts.playSilentUtterance(pause.toLong(), TextToSpeech.QUEUE_ADD, "s${n++}")
        }
    }

    /** The most natural voice already on the phone: this language and country, offline, highest quality, neural if named so. */
    private fun pickVoice(loc: Locale): Voice? {
        val all = runCatching { tts.voices }.getOrNull() ?: return null
        fun score(v: Voice): Int {
            var sc = v.quality / 10
            if (v.locale.country == loc.country) sc += 1000
            if (!v.isNetworkConnectionRequired) sc += 500
            if (v.features.contains("notInstalled")) sc -= 5000
            if (Regex("neural|wavenet|studio|-x-.*-local", RegexOption.IGNORE_CASE).containsMatchIn(v.name)) sc += 100
            return sc
        }
        return all.filter { it.locale.language == loc.language }.maxByOrNull { score(it) }
    }

    @JavascriptInterface fun stopSpeaking() { tts.stop() }
    @JavascriptInterface fun listen(tag: String) = act.runOnUiThread { act.listen(tag) }

    // ---------------------------------------------------------------- phone
    @JavascriptInterface
    fun dial(number: String) = act.runOnUiThread {
        act.startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:$number")))
    }

    @JavascriptInterface fun takePhoto() = act.runOnUiThread { act.takePhoto() }
    @JavascriptInterface fun pickPhoto() = act.runOnUiThread { act.pickPhoto() }

    @JavascriptInterface
    fun sample(): String {
        val names = act.assets.list("samples")?.sorted().orEmpty()
        if (names.isEmpty()) return act.assets.open("sample.txt").bufferedReader().readText()
        val n = names[sampleNo++ % names.size]
        return act.assets.open("samples/$n").bufferedReader().readText()
    }

    // ---------------------------------------------------------------- plan
    @JavascriptInterface
    fun analyze(text: String, useModel: Boolean, lang: String) {
        if (useModel && busy) return
        thread {
            if (useModel) busy = true
            try {
                val t0 = System.currentTimeMillis()
                val out = py.callAttr("analyze", text, useModel, lang, SectionListener(this)).toString()
                val r = JSONObject(out)
                r.getJSONObject("metrics").put("phone_seconds", (System.currentTimeMillis() - t0) / 1000.0)
                if (useModel) r.getJSONObject("metrics").put("phone_backend", Llm.backendName.ifBlank { "CPU" })
                js("TB.onResult(${q(r.toString())}, $useModel)")
            } catch (e: Throwable) {
                js("TB.onError(${q(e.message ?: e.toString())})")
            } finally {
                if (useModel) { busy = false; Llm.release() }  // give the memory back right away
            }
        }
    }

    @JavascriptInterface fun enoughMemory(): Boolean = Llm.enoughMemory(act)

    @JavascriptInterface
    fun today(tracker: String, start: String, lang: String): String =
        py.callAttr("today", tracker, start, lang).toString()

    @JavascriptInterface
    fun gradeWords(question: String, answer: String, useModel: Boolean) {
        thread {
            val out = runCatching { py.callAttr("grade_words", question, answer, useModel).toString() }
                .getOrElse { py.callAttr("grade_words", question, answer, false).toString() }
            js("TB.onGraded(${q(out)})")
        }
    }

    // ---------------------------------------------------------------- reminders
    @JavascriptInterface
    fun setReminders(tracker: String, start: String): Int {
        val list = JSONArray(py.callAttr("reminders", tracker, start).toString())
        act.runOnUiThread { act.askNotifications() }
        return Reminders.schedule(act, list)
    }

    @JavascriptInterface
    fun shareIcs(tracker: String, start: String) {
        val f = File(act.cacheDir, "teachback_reminders.ics")
        f.writeText(py.callAttr("ics", tracker, start).toString())
        val uri = FileProvider.getUriForFile(act, "app.teachback.files", f)
        val view = Intent(Intent.ACTION_VIEW).setDataAndType(uri, "text/calendar").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        val send = Intent(Intent.ACTION_SEND).setType("text/calendar").putExtra(Intent.EXTRA_STREAM, uri)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        act.runOnUiThread {
            runCatching { act.startActivity(view) }.onFailure { act.startActivity(Intent.createChooser(send, null)) }
        }
    }

    @JavascriptInterface
    fun shareText(text: String, name: String) = act.runOnUiThread {
        act.startActivity(Intent.createChooser(
            Intent(Intent.ACTION_SEND).setType("application/json").putExtra(Intent.EXTRA_TEXT, text).putExtra(Intent.EXTRA_TITLE, name), null))
    }

    // ---------------------------------------------------------------- model download
    @JavascriptInterface
    fun modelState(): String = when {
        Llm.hasModel() -> "ready"
        downloading -> "downloading"
        else -> "none"
    }

    /** "ok", "space" (under 2 GB free) or "wifi" (on mobile data and not forced). */
    @JavascriptInterface
    fun canDownload(force: Boolean): String {
        if (StatFs(act.filesDir.path).availableBytes < 2_000_000_000L) return "space"
        val cm = act.getSystemService(ConnectivityManager::class.java)
        val caps = cm.getNetworkCapabilities(cm.activeNetwork)
        val unmetered = caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED) == true
        return if (!unmetered && !force) "wifi" else "ok"
    }

    @JavascriptInterface
    fun downloadModel() {
        if (downloading) return
        downloading = true
        act.runOnUiThread { act.keepAwake(true) }
        thread {
            try {
                Llm.download { d, t -> js("TB.onDownload(${d / 1_000_000}, ${t / 1_000_000})") }
                js("TB.onModelState('ready')")
            } catch (e: InterruptedException) {
                js("TB.onModelState('none')")
            } catch (e: Throwable) {
                js("TB.onModelState('none', ${q(e.message)})")
            } finally {
                downloading = false
                act.runOnUiThread { act.keepAwake(false) }
            }
        }
    }

    @JavascriptInterface fun pauseDownload() = Llm.pause()

    /** One tiny prompt, so the patient (or we) can see the AI answer on this phone. */
    @JavascriptInterface
    fun aiTest() {
        if (busy) return
        thread {
            busy = true
            val t0 = System.currentTimeMillis()
            val out = JSONObject()
            try {
                val text = Llm.generate("You rewrite medical words in plain English. Answer with JSON only.",
                    "Rewrite in plain words: \"Take furosemide 40 mg PO daily.\" Answer as {\"text\": \"...\"}")
                out.put("ok", true).put("text", text)
            } catch (e: Throwable) {
                out.put("ok", false).put("text", "${e.javaClass.simpleName}: ${e.message}")
            }
            out.put("seconds", (System.currentTimeMillis() - t0) / 1000.0).put("backend", Llm.backendName)
            busy = false
            Llm.release()
            js("TB.onAiTest(${q(out.toString())})")
        }
    }
}
