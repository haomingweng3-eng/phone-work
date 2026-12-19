package com.phonework.grokbot

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.SystemClock
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import com.getcapacitor.JSArray
import com.getcapacitor.JSObject
import java.security.MessageDigest

/**
 * Separate opt-in NotificationListenerService for high-priority user-selected notices.
 * Hard-filters OTP/verification codes, hides text on lock screen, and routes tapped notices
 * into MainActivity's reviewable ACTION_SEND flow (never auto-uploading silently).
 */
class ImportantMessages : NotificationListenerService() {
    companion object {
        const val CHANNEL = "phonework_important_messages"
        const val STORE = "phonework_notice_rules"
        const val DEFAULT_TERMS = "截止、改期、取消、变更、紧急、务必、请确认、断网"
        private val OTP_PATTERN = Regex(
            "验证码|动态口令|校验码|一次性密码|\\bOTP\\b|verification code|security code",
            RegexOption.IGNORE_CASE
        )

        fun isAccessGranted(ctx: Context): Boolean {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
                val nm = ctx.getSystemService(NotificationManager::class.java)
                if (nm != null) {
                    return nm.isNotificationListenerAccessGranted(
                        ComponentName(ctx, ImportantMessages::class.java)
                    )
                }
            }
            val flat = Settings.Secure.getString(ctx.contentResolver, "enabled_notification_listeners").orEmpty()
            return flat.contains(ComponentName(ctx, ImportantMessages::class.java).flattenToString())
        }

        fun config(ctx: Context): JSObject {
            val prefs = ctx.getSharedPreferences(STORE, Context.MODE_PRIVATE)
            val nm = ctx.getSystemService(NotificationManager::class.java)
            val pm = ctx.packageManager
            val apps = runCatching {
                pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
                    .filter { it.activityInfo.packageName != ctx.packageName }
                    .distinctBy { it.activityInfo.packageName }
                    .sortedBy { it.loadLabel(pm).toString() }
            }.getOrDefault(emptyList())
            val list = JSArray()
            for (app in apps) {
                list.put(
                    JSObject()
                        .put("id", app.activityInfo.packageName)
                        .put("label", app.loadLabel(pm).toString())
                )
            }
            val postEnabled = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && nm != null) {
                nm.areNotificationsEnabled() &&
                    nm.getNotificationChannel(CHANNEL)?.importance != NotificationManager.IMPORTANCE_NONE
            } else {
                nm?.areNotificationsEnabled() ?: false
            }
            return JSObject()
                .put("apps", list)
                .put("selected", JSArray(prefs.getStringSet("apps", emptySet()).orEmpty().toList()))
                .put("terms", prefs.getString("terms", DEFAULT_TERMS) ?: DEFAULT_TERMS)
                .put("access", isAccessGranted(ctx))
                .put("post", postEnabled)
        }

        fun save(ctx: Context, selectedApps: Set<String>, terms: String): JSObject {
            val cleanTerms = terms.trim().take(300)
            ctx.getSharedPreferences(STORE, Context.MODE_PRIVATE)
                .edit()
                .putStringSet("apps", selectedApps)
                .putString("terms", cleanTerms)
                .apply()
            return config(ctx)
        }
    }

    private val recent = linkedMapOf<String, Long>()

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        val pkg = sbn.packageName
        if (pkg == packageName || sbn.isOngoing || (sbn.notification.flags and Notification.FLAG_GROUP_SUMMARY) != 0) {
            return
        }
        val prefs = getSharedPreferences(STORE, Context.MODE_PRIVATE)
        if (!prefs.getStringSet("apps", emptySet()).orEmpty().contains(pkg)) return
        val extras = sbn.notification.extras ?: return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
        val body = (extras.getCharSequence(Notification.EXTRA_BIG_TEXT)
            ?: extras.getCharSequence(Notification.EXTRA_TEXT))?.toString()?.trim().orEmpty()
        if (body.isEmpty()) return
        val text = (if (title.isNotBlank()) "$title\n$body" else body).take(2000)
        if (OTP_PATTERN.containsMatchIn(text)) return

        val terms = (prefs.getString("terms", DEFAULT_TERMS) ?: DEFAULT_TERMS)
            .split('、', ',', '，', '\n')
            .map { it.trim() }
            .filter { it.isNotEmpty() }
        if (terms.none { text.contains(it, ignoreCase = true) }) return

        val key = MessageDigest.getInstance("SHA-256")
            .digest("$pkg\n$text".toByteArray())
            .joinToString("") { "%02x".format(it) }
        val now = SystemClock.elapsedRealtime()
        recent.entries.removeAll { now - it.value > 600_000L }
        if (key in recent) return

        val nm = getSystemService(NotificationManager::class.java) ?: return
        if (!nm.areNotificationsEnabled()) return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, "重要消息守卫", NotificationManager.IMPORTANCE_HIGH)
            )
            if (nm.getNotificationChannel(CHANNEL)?.importance == NotificationManager.IMPORTANCE_NONE) return
        }

        val label = runCatching {
            packageManager.getApplicationLabel(packageManager.getApplicationInfo(pkg, 0)).toString()
        }.getOrDefault(pkg)
        val review = Intent(this, MainActivity::class.java).apply {
            action = Intent.ACTION_SEND
            type = "text/plain"
            addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP)
            putExtra(Intent.EXTRA_TEXT, "【来自 $label 的重要通知，仅供核对】\n$text")
        }
        val tap = PendingIntent.getActivity(
            this,
            key.hashCode(),
            review,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        val reminder = builder
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("Phone Work · 重要消息")
            .setContentText("$label 有一条匹配关键词的消息，点开核对")
            .setVisibility(Notification.VISIBILITY_SECRET)
            .setAutoCancel(true)
            .setContentIntent(tap)
            .build()
        if (recent.size >= 100) recent.remove(recent.keys.first())
        recent[key] = now
        nm.notify(key, 7201, reminder)
    }
}
