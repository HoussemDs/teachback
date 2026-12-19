package app.teachback

import android.content.Context
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.ConversationConfig
import com.google.ai.edge.litertlm.Contents
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.SamplerConfig
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL

/** On-device Qwen2.5 1.5B. Python calls generate() through Chaquopy. */
object Llm {
    const val MODEL_FILE = "Qwen2.5-1.5B-Instruct_multi-prefill-seq_q8_ekv4096.litertlm"
    private const val URL_BASE =
        "https://huggingface.co/litert-community/Qwen2.5-1.5B-Instruct/resolve/main/"
    private lateinit var appContext: Context
    private var engine: Engine? = null
    @Volatile var backendName = "not loaded"
    @Volatile private var paused = false

    fun init(ctx: Context) { appContext = ctx.applicationContext }

    fun modelFile() = File(appContext.filesDir, MODEL_FILE)
    fun hasModel() = modelFile().let { it.exists() && it.length() > 1_500_000_000L }

    /** Resumable download. progress(bytesDone, bytesTotal). */
    fun pause() { paused = true }

    fun download(progress: (Long, Long) -> Unit) {
        paused = false
        val part = File(appContext.filesDir, "$MODEL_FILE.part")
        var url = URL(URL_BASE + MODEL_FILE)
        var conn: HttpURLConnection
        var tries = 0
        while (true) {
            val have = if (part.exists()) part.length() else 0L
            conn = url.openConnection() as HttpURLConnection
            conn.connectTimeout = 20000; conn.readTimeout = 30000
            if (have > 0) conn.setRequestProperty("Range", "bytes=$have-")
            conn.instanceFollowRedirects = true
            try {
                val code = conn.responseCode
                if (code != 200 && code != 206) throw RuntimeException("HTTP $code")
                val total = have.let { if (code == 206) it else 0L } + conn.contentLengthLong
                val append = code == 206
                var done = if (append) have else 0L
                conn.inputStream.use { inp ->
                    FileOutputStream(part, append).use { out ->
                        val buf = ByteArray(1 shl 16)
                        var last = 0L
                        while (true) {
                            if (paused) throw InterruptedException("paused")
                            val n = inp.read(buf); if (n < 0) break
                            out.write(buf, 0, n); done += n
                            val now = System.currentTimeMillis()
                            if (now - last > 500) { progress(done, total); last = now }
                        }
                    }
                }
                break
            } catch (e: InterruptedException) {
                throw e
            } catch (e: Exception) {
                if (++tries > 20) throw e
                Thread.sleep(2000)
            }
        }
        part.renameTo(modelFile())
    }

    /**
     * CPU only, with half the cores. The GPU is faster, but on phones it is shared with the screen:
     * a 1.6 GB model on it froze and overheated a test phone. The model is loaded only when a plan
     * asks for it and released when the app is not on screen or the camera opens.
     */
    @Synchronized
    private fun ensureEngine(): Engine {
        engine?.let { return it }
        val threads = (Runtime.getRuntime().availableProcessors() / 2).coerceIn(2, 4)
        val e = Engine(EngineConfig(
            modelPath = modelFile().absolutePath,
            backend = Backend.CPU(threadCount = threads),
            maxNumTokens = 4096,  // the model file is built for a 4096-token cache (ekv4096)
            cacheDir = appContext.cacheDir.path,
        ))
        e.initialize()
        engine = e
        backendName = "CPU, $threads threads"
        return e
    }

    /** Frees the model's memory (about 2 GB). Waits for a running answer to finish first. */
    @JvmStatic
    @Synchronized
    fun release() {
        engine?.let { runCatching { it.close() } }
        engine = null
        backendName = "not loaded"
    }

    /** Phones with less than about 6 GB of memory cannot hold this model next to the camera and the screen. */
    fun enoughMemory(ctx: Context): Boolean {
        val mi = android.app.ActivityManager.MemoryInfo()
        ctx.getSystemService(android.app.ActivityManager::class.java).getMemoryInfo(mi)
        return mi.totalMem >= 5_500_000_000L
    }

    /** Called from Python. One fresh conversation per call keeps prompts independent. */
    @JvmStatic
    @Synchronized
    fun generate(system: String, user: String): String {
        // Stop before the phone overheats; the plan keeps its checked plain sentences.
        val pm = appContext.getSystemService(android.os.PowerManager::class.java)
        if (android.os.Build.VERSION.SDK_INT >= 29 && pm.currentThermalStatus >= android.os.PowerManager.THERMAL_STATUS_SEVERE) {
            release()
            throw IllegalStateException("The phone is too hot. The AI stopped to let it cool down.")
        }
        val eng = ensureEngine()
        val cfg = ConversationConfig(
            systemInstruction = Contents.of(system),
            samplerConfig = SamplerConfig(topK = 20, topP = 0.9, temperature = 0.2),
            maxOutputToken = 700,
        )
        eng.createConversation(cfg).use { c -> return c.sendMessage(user).toString() }
    }
}
