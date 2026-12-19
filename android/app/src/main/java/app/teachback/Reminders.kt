package app.teachback

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import org.json.JSONArray

/** Dose alarms. Each one rings a notification with the medicine name and a "Taken" button. */
object Reminders {
    private const val CHANNEL = "doses"
    private const val PREFS = "tb"

    fun channel(ctx: Context) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CHANNEL) == null) {
            nm.createNotificationChannel(NotificationChannel(CHANNEL, "Medicine reminders", NotificationManager.IMPORTANCE_HIGH)
                .apply { description = "A reminder at each dose time from your hospital letter" })
        }
    }

    private fun pending(ctx: Context, i: Int, label: String = "", key: String = ""): PendingIntent =
        PendingIntent.getBroadcast(ctx, i,
            Intent(ctx, DoseAlarm::class.java).putExtra("label", label).putExtra("key", key).putExtra("id", i),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    /** list: [[epochMs, label, key], ...]. Replaces any earlier alarms. Returns how many were set. */
    fun schedule(ctx: Context, list: JSONArray): Int {
        channel(ctx)
        val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val am = ctx.getSystemService(AlarmManager::class.java)
        val old = prefs.getInt("alarm_count", 0)
        for (i in 0 until old) am.cancel(pending(ctx, i))
        val now = System.currentTimeMillis()
        var n = 0
        for (i in 0 until list.length()) {
            val a = list.getJSONArray(i)
            val at = a.getLong(0)
            if (at <= now) continue
            val pi = pending(ctx, n, a.getString(1), a.getString(2))
            val exact = Build.VERSION.SDK_INT < Build.VERSION_CODES.S || am.canScheduleExactAlarms()
            if (exact) am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi)
            else am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi)
            n++
        }
        prefs.edit().putInt("alarm_count", n).putString("alarms", list.toString()).apply()
        return n
    }

    /** Adds a tick for this dose, the same way the Today screen saves it. */
    fun markTaken(ctx: Context, key: String) {
        val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val done = runCatching { JSONArray(prefs.getString("done", "[]")) }.getOrElse { JSONArray() }
        for (i in 0 until done.length()) if (done.getString(i) == key) return
        done.put(key)
        prefs.edit().putString("done", done.toString()).apply()
    }
}

class DoseAlarm : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        Reminders.channel(ctx)
        val id = intent.getIntExtra("id", 0)
        val label = intent.getStringExtra("label") ?: ""
        val key = intent.getStringExtra("key") ?: ""
        val fr = ctx.getSharedPreferences("tb", Context.MODE_PRIVATE).getString("lang", "en")
        val (title, taken) = when (fr) {
            "fr" -> "C'est l'heure de prendre" to "Pris"
            "es" -> "Es hora de tomar" to "Tomado"
            else -> "Time to take" to "Taken"
        }
        val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE)
        val takenPi = PendingIntent.getBroadcast(ctx, 100000 + id,
            Intent(ctx, DoseTaken::class.java).putExtra("key", key).putExtra("id", id),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val n = android.app.Notification.Builder(ctx, "doses")
            .setSmallIcon(android.R.drawable.ic_popup_reminder)
            .setContentTitle("$title $label")
            .setStyle(android.app.Notification.BigTextStyle().bigText("$title $label"))
            .setContentIntent(open)
            .setAutoCancel(true)
            .setCategory(android.app.Notification.CATEGORY_REMINDER)
            .addAction(android.app.Notification.Action.Builder(null, taken, takenPi).build())
            .build()
        runCatching { ctx.getSystemService(NotificationManager::class.java).notify(id, n) }
    }
}

class DoseTaken : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        Reminders.markTaken(ctx, intent.getStringExtra("key") ?: return)
        ctx.getSystemService(NotificationManager::class.java).cancel(intent.getIntExtra("id", 0))
    }
}

/** Alarms are cleared when the phone restarts; set them again from the saved list. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val saved = ctx.getSharedPreferences("tb", Context.MODE_PRIVATE).getString("alarms", null) ?: return
        runCatching { Reminders.schedule(ctx, JSONArray(saved)) }
    }
}
