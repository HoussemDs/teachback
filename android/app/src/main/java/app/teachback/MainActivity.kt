package app.teachback

import android.Manifest
import android.annotation.SuppressLint
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.speech.RecognizerIntent
import android.view.WindowManager
import android.webkit.WebView
import android.webkit.WebViewClient
import android.content.Intent
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.FileProvider
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import java.io.File

/** Hosts the page in assets/ui and gives it the phone's camera, voice, alarms and on-device model. */
class MainActivity : ComponentActivity() {
    private lateinit var web: WebView
    private lateinit var bridge: Bridge
    private var photoUri: Uri? = null

    private val pick = registerForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) readPhoto(uri) else bridge.js("TB.onPhotoCancel()")
    }
    private val shoot = registerForActivityResult(ActivityResultContracts.TakePicture()) { ok ->
        val u = photoUri
        if (ok && u != null) readPhoto(u) else bridge.js("TB.onPhotoCancel()")
    }
    private val speech = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        val text = r.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() ?: ""
        bridge.js("TB.onHeard(${q(text)})")
    }
    private val notifyPerm = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
        Llm.init(this)
        web = WebView(this)
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            // Follow the phone's own text size setting (Settings > Display > Font size).
            textZoom = (resources.configuration.fontScale * 100).toInt()
        }
        web.webViewClient = WebViewClient()
        bridge = Bridge(this, web)
        web.addJavascriptInterface(bridge, "Android")
        web.loadUrl("file:///android_asset/ui/index.html")
        setContentView(web)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                web.evaluateJavascript("window.TB ? TB.back() : false") { handled ->
                    if (handled != "true") finish()
                }
            }
        })
    }

    // Free the model when the app leaves the screen, so the phone keeps its memory.
    override fun onStop() {
        super.onStop()
        if (!bridge.busy) Thread { Llm.release() }.start()
    }

    override fun onResume() {
        super.onResume()
        // A "Taken" tap on a notification may have ticked a dose while the app was closed.
        if (::bridge.isInitialized) bridge.js("window.TB && TB.reloadDone()")
    }

    override fun onDestroy() {
        bridge.shutdown()
        super.onDestroy()
    }

    fun keepAwake(on: Boolean) {
        if (on) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    fun takePhoto() {
        if (!bridge.busy) Thread { Llm.release() }.start()
        val f = File(cacheDir, "letter.jpg")
        photoUri = FileProvider.getUriForFile(this, "app.teachback.files", f)
        shoot.launch(photoUri!!)
    }

    fun pickPhoto() = pick.launch("image/*")

    private fun readPhoto(uri: Uri) {
        bridge.js("TB.onPhotoStart()")
        val img = runCatching { InputImage.fromFilePath(this, uri) }.getOrElse {
            bridge.js("TB.onPhotoText('')"); return
        }
        TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS).process(img)
            .addOnSuccessListener { r ->
                Thread {
                    val text = runCatching { Python.getInstance().getModule("entry").callAttr("clean", r.text).toString() }
                        .getOrElse { r.text }
                    bridge.js("TB.onPhotoText(${q(text)})")
                }.start()
            }
            .addOnFailureListener { bridge.js("TB.onPhotoText('')") }
    }

    fun listen(tag: String) {
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, tag)
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
        runCatching { speech.launch(i) }.onFailure { bridge.js("TB.onHeard('')") }
    }

    fun askNotifications() {
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            notifyPerm.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }
}
