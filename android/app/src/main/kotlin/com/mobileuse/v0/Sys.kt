package com.mobileuse.v0

import android.app.ActivityManager
import android.app.KeyguardManager
import android.app.usage.StorageStatsManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.camera2.CameraAccessException
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.icu.util.Calendar
import android.icu.util.ChineseCalendar
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.net.wifi.WifiManager
import android.os.BatteryManager
import android.os.Build
import android.os.Environment
import android.os.PowerManager
import android.os.StatFs
import android.os.SystemClock
import android.os.storage.StorageManager
import android.provider.CalendarContract
import android.provider.Settings
import android.view.KeyEvent
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.IOException
import java.io.InputStreamReader
import java.nio.charset.StandardCharsets
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.concurrent.ConcurrentHashMap

/**
 * 系统动作和系统状态（0.5，问答 121、122：能在手机上做的都做进 V0，作品直接复用，adb 只当实验端的兜底）。
 * 都是系统公开的接口、不用用户另给权限的：媒体键、媒体音量、响铃模式（调成静音要「勿扰」权限，交还）、手电筒、电量、存储、
 * 机型和系统版本、时间和农历、网络、读系统设置的值、清后台、打开意图。要用户另给权限的（通知使用权读「在放什么」、
 * 定位权限读 WLAN 的名字、改系统设置）这里不做，读不到就如实说读不到。
 */
internal object Sys {
    // ---------------------------------------------------------------- 媒体键、音量、响铃模式

    private val MEDIA_KEYS = linkedMapOf(
        "play" to KeyEvent.KEYCODE_MEDIA_PLAY, "pause" to KeyEvent.KEYCODE_MEDIA_PAUSE,
        "play_pause" to KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, "next" to KeyEvent.KEYCODE_MEDIA_NEXT,
        "previous" to KeyEvent.KEYCODE_MEDIA_PREVIOUS, "stop" to KeyEvent.KEYCODE_MEDIA_STOP,
        // 0.5.2（问答 163）：快进、快退（腾讯视频一下跳十几秒，跳多少是 App 定的）
        "fast_forward" to KeyEvent.KEYCODE_MEDIA_FAST_FORWARD, "rewind" to KeyEvent.KEYCODE_MEDIA_REWIND)

    private fun audio(ctx: Context): AudioManager = ctx.getSystemService(AudioManager::class.java)!!

    /** 发一个媒体键（按下、抬起），系统交给正在放或者最近放过的那个 App；回发之前有没有声音在放。 */
    fun media(ctx: Context, key: String): JSONObject {
        val am = audio(ctx)
        val out = JSONObject().put("music_active", am.isMusicActive)
        val code = MEDIA_KEYS[key] ?: -1
        if (key == "state") {
            return out.put("ok", true)
        }
        if (code < 0) {
            return out.put("ok", false).put("error", "不认得的媒体键：$key")
        }
        val t = SystemClock.uptimeMillis()
        am.dispatchMediaKeyEvent(KeyEvent(t, t, KeyEvent.ACTION_DOWN, code, 0))
        am.dispatchMediaKeyEvent(KeyEvent(t, t, KeyEvent.ACTION_UP, code, 0))
        return out.put("ok", true).put("key", key)
    }

    private fun stream(name: String): Int = when (name) {
        "ring" -> AudioManager.STREAM_RING
        "notification" -> AudioManager.STREAM_NOTIFICATION
        "alarm" -> AudioManager.STREAM_ALARM
        "call" -> AudioManager.STREAM_VOICE_CALL
        "system" -> AudioManager.STREAM_SYSTEM
        "accessibility" -> AudioManager.STREAM_ACCESSIBILITY
        else -> AudioManager.STREAM_MUSIC
    }

    /**
     * 音量：op 为 get（只读）、set（value 是格数）、fraction（value 是 0～1，按最大格数算）、adjust（dir 是 raise / lower /
     * mute / unmute，steps 次）。不弹音量条（flags 0）：读屏用户听得到声音变了，弹条会抢读屏的焦点。回改完以后的格数。
     */
    fun volume(ctx: Context, req: JSONObject): JSONObject {
        val am = audio(ctx)
        val name = req.optString("stream", "music")
        val s = stream(name)
        val maxV = am.getStreamMaxVolume(s)
        val minV = am.getStreamMinVolume(s)
        val out = JSONObject().put("stream", name).put("before", am.getStreamVolume(s))
        try {
            when (req.optString("op", "get")) {
                "set" -> am.setStreamVolume(s, Math.max(minV, Math.min(maxV, req.optInt("value"))), 0)
                "fraction" -> am.setStreamVolume(s,
                    Math.max(minV, Math.min(maxV, Math.round(maxV * req.optDouble("value")).toInt())), 0)
                "adjust" -> {
                    val d = when (req.optString("dir", "raise")) {
                        "lower" -> AudioManager.ADJUST_LOWER
                        "mute" -> AudioManager.ADJUST_MUTE
                        "unmute" -> AudioManager.ADJUST_UNMUTE
                        else -> AudioManager.ADJUST_RAISE
                    }
                    for (i in 0 until Math.max(1, req.optInt("steps", 1))) {
                        am.adjustStreamVolume(s, d, 0)
                    }
                }
                else -> {}
            }
        } catch (e: SecurityException) {   // 勿扰模式开着时改铃声这类音量会被拒
            out.put("ok", false).put("error", e.toString())
        }
        if (!out.has("ok")) {
            out.put("ok", true)
        }
        return out.put("volume", am.getStreamVolume(s)).put("min", minV).put("max", maxV).put("muted", am.isStreamMute(s))
    }

    /** 响铃模式：op 为 get 或 set（mode 是 normal / vibrate / silent）。调成或调出静音要「勿扰」权限，没有就如实回错。 */
    fun ringer(ctx: Context, req: JSONObject): JSONObject {
        val am = audio(ctx)
        val names = arrayOf("silent", "vibrate", "normal")   // RINGER_MODE_SILENT = 0、VIBRATE = 1、NORMAL = 2
        val out = JSONObject().put("before", names[am.ringerMode])
        if (req.optString("op", "get") == "set") {
            val m = when (req.optString("mode")) {
                "silent" -> 0
                "vibrate" -> 1
                else -> 2
            }
            try {
                am.ringerMode = m
            } catch (e: SecurityException) {
                out.put("ok", false).put("error", e.toString())
            }
        }
        if (!out.has("ok")) {
            out.put("ok", true)
        }
        return out.put("mode", names[am.ringerMode])
    }

    // ---------------------------------------------------------------- 手电筒

    /** 手电筒的状态：系统通过回调告诉我们（服务一起来就登记，见 V0Service），这里存着。 */
    val TORCH: MutableMap<String, Boolean> = ConcurrentHashMap()

    /** 带闪光灯的摄像头：后置的优先，没有就第一个带闪光灯的；都没有回 null。相机服务出错时抛 CameraAccessException。 */
    fun flashCamera(ctx: Context): String? {
        val cm = ctx.getSystemService(CameraManager::class.java)!!
        var any: String? = null
        for (id in cm.cameraIdList) {
            val c = cm.getCameraCharacteristics(id)
            val flash = c.get(CameraCharacteristics.FLASH_INFO_AVAILABLE)
            if (flash != null && flash) {
                val facing = c.get(CameraCharacteristics.LENS_FACING)
                if (facing != null && facing == CameraCharacteristics.LENS_FACING_BACK) {
                    return id
                }
                if (any == null) {
                    any = id
                }
            }
        }
        return any
    }

    /** 手电筒：op 为 get、on、off。开关以后等系统回调说状态变了（最多 1 秒），回现在开着没有。相机正被别的 App 用着时开不了。 */
    fun torch(ctx: Context, op: String): JSONObject {
        val out = JSONObject()
        val camera = try {
            flashCamera(ctx)
        } catch (e: CameraAccessException) {
            return out.put("ok", false).put("error", e.toString())
        }
        val id = camera ?: return out.put("ok", false).put("error", "没有带闪光灯的摄像头")
        val before = TORCH[id]
        out.put("camera", id).put("before", before ?: JSONObject.NULL)
        if (op == "on" || op == "off") {
            val want = op == "on"
            try {
                ctx.getSystemService(CameraManager::class.java)!!.setTorchMode(id, want)
            } catch (e: CameraAccessException) {
                return out.put("ok", false).put("error", e.toString())
            } catch (e: IllegalArgumentException) {
                return out.put("ok", false).put("error", e.toString())
            }
            var i = 0
            while (i < 20 && want != TORCH[id]) {
                Thread.sleep(50)
                i++
            }
        }
        val now = TORCH[id]
        return out.put("ok", true).put("on", now ?: JSONObject.NULL)
    }

    // ---------------------------------------------------------------- 电量、存储、机型、时间、网络、系统设置

    fun battery(ctx: Context): JSONObject {
        val bm = ctx.getSystemService(BatteryManager::class.java)!!
        val f = IntentFilter(Intent.ACTION_BATTERY_CHANGED)
        val st = if (Build.VERSION.SDK_INT >= 33) ctx.registerReceiver(null, f, Context.RECEIVER_NOT_EXPORTED)
        else ctx.registerReceiver(null, f)
        val out = JSONObject().put("ok", true)
            .put("level", bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY))
            .put("charging", bm.isCharging)
        if (st != null) {
            val plugged = when (st.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0)) {
                BatteryManager.BATTERY_PLUGGED_AC -> "ac"
                BatteryManager.BATTERY_PLUGGED_USB -> "usb"
                BatteryManager.BATTERY_PLUGGED_WIRELESS -> "wireless"
                0 -> ""
                else -> "other"
            }
            out.put("plugged", plugged)
                .put("full", st.getIntExtra(BatteryManager.EXTRA_STATUS, 0) == BatteryManager.BATTERY_STATUS_FULL)
                .put("temp_c", st.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) / 10.0)
        }
        return out
    }

    /** 存储：系统给的总量和可用（和设置里显示的一样按 1000 进位、总量是标称的 256 GB 这种），另附 /data 分区的。 */
    fun storage(ctx: Context): JSONObject {
        val out = JSONObject().put("ok", true)
        try {
            val ssm = ctx.getSystemService(StorageStatsManager::class.java)!!
            out.put("total", ssm.getTotalBytes(StorageManager.UUID_DEFAULT)).put("free", ssm.getFreeBytes(StorageManager.UUID_DEFAULT))
        } catch (e: IOException) {
            out.put("stats_error", e.toString())
        } catch (e: RuntimeException) {
            out.put("stats_error", e.toString())
        }
        val fs = StatFs(Environment.getDataDirectory().path)
        return out.put("data_total", fs.totalBytes).put("data_free", fs.availableBytes)
    }

    /** 读一项系统属性（getprop）。一加的版本号开头有个看不见的 U+200E，去掉；再去掉两头码位不大于空格的字（和 Java 的 trim 一样）。 */
    fun prop(key: String): String = try {
        val p = ProcessBuilder("getprop", key).redirectErrorStream(true).start()
        BufferedReader(InputStreamReader(p.inputStream, StandardCharsets.UTF_8)).use { r ->
            r.readLine()?.replace("‎", "")?.trim { it <= ' ' } ?: ""
        }
    } catch (e: IOException) {
        ""
    }

    fun info(): JSONObject = JSONObject().put("ok", true).put("manufacturer", Build.MANUFACTURER).put("brand", Build.BRAND)
        .put("model", Build.MODEL).put("device", Build.DEVICE).put("android", Build.VERSION.RELEASE)
        .put("sdk", Build.VERSION.SDK_INT).put("security_patch", Build.VERSION.SECURITY_PATCH).put("display", Build.DISPLAY)
        .put("market_name", prop("ro.vendor.oplus.market.name")).put("rom", prop("ro.build.version.oplusrom"))
        .put("ota_display", prop("persist.sys.oplus.ota_ver_display"))

    /**
     * 现在的时间、时区，和农历（安卓自带的 ICU 中国历法：干支纪年里的第几年、月、是不是闰月、日）。
     * 给了 at_ms 就算那一刻的农历（「明天农历几号」）。
     */
    fun clock(req: JSONObject): JSONObject {
        val now = System.currentTimeMillis()
        val tz = TimeZone.getDefault()
        val f = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.ROOT)
        f.timeZone = tz
        val cc = ChineseCalendar()
        cc.timeInMillis = req.optLong("at_ms", now)
        val lunar = JSONObject().put("cycle_year", cc.get(Calendar.YEAR))
            .put("month", cc.get(Calendar.MONTH) + 1)
            .put("leap", cc.get(Calendar.IS_LEAP_MONTH) == 1)
            .put("day", cc.get(Calendar.DAY_OF_MONTH))
        return JSONObject().put("ok", true).put("now_ms", now).put("tz", tz.id).put("local", f.format(Date(now)))
            .put("lunar", lunar)
    }

    /** 网络：现在用的是 WLAN 还是移动数据、通没通外网；WLAN 的名字没有定位权限读不到（回 <unknown ssid>，如实回）。 */
    @Suppress("DEPRECATION")
    fun network(ctx: Context): JSONObject {
        val cm = ctx.getSystemService(ConnectivityManager::class.java)!!
        val out = JSONObject().put("ok", true)
        val n = cm.activeNetwork
        val nc = if (n == null) null else cm.getNetworkCapabilities(n)
        val t = JSONArray()
        if (nc != null) {
            if (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) {
                t.put("wifi")
            }
            if (nc.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) {
                t.put("cellular")
            }
            if (nc.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) {
                t.put("ethernet")
            }
            if (nc.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
                t.put("vpn")
            }
            out.put("internet", nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET))
                .put("validated", nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED))
        } else {
            out.put("internet", false).put("validated", false)
        }
        out.put("transports", t)
        val wm = ctx.getSystemService(WifiManager::class.java)!!
        out.put("wifi_enabled", wm.isWifiEnabled)
        val wi = wm.connectionInfo
        if (wi != null && wi.networkId != -1) {
            out.put("ssid", wi.ssid).put("signal", wm.calculateSignalLevel(wi.rssi)).put("signal_max", wm.maxSignalLevel)
        }
        return out
    }

    /** 读一项系统设置（ns 是 system / secure / global）；读不到（安卓 12 起不让 App 读没公开的项）如实回错。 */
    fun setting(ctx: Context, ns: String, key: String): JSONObject {
        val out = JSONObject().put("ns", ns).put("key", key)
        return try {
            val cr = ctx.contentResolver
            val v = when (ns) {
                "secure" -> Settings.Secure.getString(cr, key)
                "global" -> Settings.Global.getString(cr, key)
                else -> Settings.System.getString(cr, key)
            }
            out.put("ok", true).put("value", v ?: JSONObject.NULL)
        } catch (e: RuntimeException) {
            out.put("ok", false).put("error", e.toString())
        }
    }

    /**
     * 打开时另加的标记（0.6.1）：flags 是 ["clear_task", "clear_top"] 里的几个，和 am start 的 --activity-clear-task、
     * --activity-clear-top 一样（clear_task：清掉这个 App 叠着的页、从主页重开；clear_top：开链接时把上面的页关掉）。
     */
    fun flags(req: JSONObject): Int {
        val a = req.optJSONArray("flags") ?: return 0
        var f = 0
        for (i in 0 until a.length()) {
            f = f or when (a.optString(i)) {
                "clear_task" -> Intent.FLAG_ACTIVITY_CLEAR_TASK
                "clear_top" -> Intent.FLAG_ACTIVITY_CLEAR_TOP
                "single_top" -> Intent.FLAG_ACTIVITY_SINGLE_TOP
                else -> throw IllegalArgumentException("不认得的 flag：" + a.optString(i))
            }
        }
        return f
    }

    /** 屏幕亮没亮、锁没锁（0.6.1，代替 adb 的 dumpsys power | grep mWakefulness）。 */
    fun screen(ctx: Context): JSONObject {
        val pm = ctx.getSystemService(PowerManager::class.java)!!
        val km = ctx.getSystemService(KeyguardManager::class.java)!!
        return JSONObject().put("ok", true).put("interactive", pm.isInteractive).put("locked", km.isKeyguardLocked)
            .put("secure", km.isDeviceSecure)
    }

    /**
     * 下一个闹钟（0.6.1；系统公开的只有「下一个」，AlarmManager.getNextAlarmClock）：什么时候响、谁定的。
     * 实验端原来读 dumpsys alarm 能看到时钟 App 排着的所有闹钟，手机上看不到全部，要全部就打开闹钟列表读。
     */
    fun nextAlarm(ctx: Context): JSONObject {
        val am = ctx.getSystemService(android.app.AlarmManager::class.java)!!
        val next = am.nextAlarmClock ?: return JSONObject().put("ok", true).put("next", JSONObject.NULL)
        val f = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.ROOT)
        f.timeZone = TimeZone.getDefault()
        return JSONObject().put("ok", true).put("next", JSONObject().put("at_ms", next.triggerTime)
            .put("local", f.format(Date(next.triggerTime))).put("pkg", next.showIntent?.creatorPackage ?: JSONObject.NULL))
    }

    /**
     * 调用系统内置「时钟」应用官方 ACTION_SET_ALARM 接口创建真实可见、带课程标签并已开启的闹钟。
     * 在 ColorOS 上会在「时钟」列表里真实生成闹钟并点亮状态栏闹钟图标。
     */
    fun setSystemClockAlarm(ctx: Context, hour: Int, minute: Int, label: String): JSONObject {
        if (hour !in 0..23 || minute !in 0..59) {
            return JSONObject().put("ok", false).put("error", "闹钟时间无效：$hour:$minute")
        }
        val intent = Intent(android.provider.AlarmClock.ACTION_SET_ALARM).apply {
            putExtra(android.provider.AlarmClock.EXTRA_HOUR, hour)
            putExtra(android.provider.AlarmClock.EXTRA_MINUTES, minute)
            putExtra(android.provider.AlarmClock.EXTRA_SKIP_UI, true)
            if (label.isNotBlank()) putExtra(android.provider.AlarmClock.EXTRA_MESSAGE, label.trim())
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        val hm = String.format(Locale.ROOT, "%02d:%02d", hour, minute)
        return try {
            ctx.startActivity(intent)
            JSONObject().put("ok", true).put("hour", hour).put("minute", minute).put("hm", hm).put("label", label)
        } catch (e: RuntimeException) {
            // Fallback to AlarmManager.setAlarmClock if device has no Clock app handler
            setSilentAlarm(ctx, JSONObject().put("hour", hour).put("minute", minute).put("label", label))
        }
    }

    /**
     * 后台静默设置真实系统闹钟（AlarmManager.setAlarmClock），不拉起时钟界面、不切换当前页面。
     * 参数：{hour(0..23), minute(0..59), label?, detail?, year?, month?, day?}。
     * 如果指定日期时间已过（例如演示查历史某天课表并按该课时间定闹钟），自动顺延到下一次该整点时刻，与系统时钟行为一致。
     */
    fun setSilentAlarm(ctx: Context, req: JSONObject): JSONObject {
        val hour = req.optInt("hour", -1)
        val minute = req.optInt("minute", -1)
        if (hour !in 0..23 || minute !in 0..59) {
            return JSONObject().put("ok", false).put("error", "闹钟时间无效：$hour:$minute")
        }
        val label = req.optString("label", "").trim().ifEmpty { "课程闹钟" }
        val detail = req.optString("detail", "").trim()
        val zone = java.time.ZoneId.systemDefault()
        val now = java.time.ZonedDateTime.now(zone)
        var target = if (req.has("year") && req.has("month") && req.has("day")) {
            runCatching {
                java.time.ZonedDateTime.of(
                    req.getInt("year"), req.getInt("month"), req.getInt("day"),
                    hour, minute, 0, 0, zone,
                )
            }.getOrElse { now.withHour(hour).withMinute(minute).withSecond(0).withNano(0) }
        } else {
            now.withHour(hour).withMinute(minute).withSecond(0).withNano(0)
        }
        if (!target.isAfter(now)) {
            target = now.withHour(hour).withMinute(minute).withSecond(0).withNano(0)
            if (!target.isAfter(now)) target = target.plusDays(1)
        }
        val triggerMs = target.toInstant().toEpochMilli()
        val hm = String.format(Locale.ROOT, "%02d:%02d", hour, minute)
        val reqCode = 4200 + (Math.abs("$hm|$label".hashCode()) % 5000)

        val nm = ctx.getSystemService(android.app.NotificationManager::class.java)
        if (nm != null) com.phonework.grokbot.phone.CourseAlarmReceiver.ensureChannel(nm)

        val fireIntent = Intent(ctx, com.phonework.grokbot.phone.CourseAlarmReceiver::class.java).apply {
            action = com.phonework.grokbot.phone.CourseAlarmReceiver.ACTION_FIRE
            putExtra(com.phonework.grokbot.phone.CourseAlarmReceiver.EXTRA_LABEL, label)
            putExtra(com.phonework.grokbot.phone.CourseAlarmReceiver.EXTRA_TIME_TEXT, hm)
            putExtra(com.phonework.grokbot.phone.CourseAlarmReceiver.EXTRA_DETAIL, detail)
            putExtra(com.phonework.grokbot.phone.CourseAlarmReceiver.EXTRA_NOTIF_ID, reqCode)
        }
        val alarmPi = android.app.PendingIntent.getBroadcast(
            ctx, reqCode, fireIntent,
            android.app.PendingIntent.FLAG_UPDATE_CURRENT or android.app.PendingIntent.FLAG_IMMUTABLE,
        )
        val showIntent = Intent(ctx, com.phonework.grokbot.MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val showPi = android.app.PendingIntent.getActivity(
            ctx, reqCode + 20000, showIntent,
            android.app.PendingIntent.FLAG_UPDATE_CURRENT or android.app.PendingIntent.FLAG_IMMUTABLE,
        )

        val am = ctx.getSystemService(android.app.AlarmManager::class.java)
            ?: return JSONObject().put("ok", false).put("error", "无法获取 AlarmManager")
        try {
            am.setAlarmClock(android.app.AlarmManager.AlarmClockInfo(triggerMs, showPi), alarmPi)
        } catch (se: SecurityException) {
            am.setAndAllowWhileIdle(android.app.AlarmManager.RTC_WAKEUP, triggerMs, alarmPi)
        }

        // Persist record locally for auditing / listing
        runCatching {
            val file = java.io.File(ctx.filesDir, "background_alarms.json")
            val arr = if (file.exists()) JSONArray(file.readText(StandardCharsets.UTF_8)) else JSONArray()
            val nextArr = JSONArray()
            for (i in 0 until arr.length()) {
                val item = arr.optJSONObject(i) ?: continue
                if (item.optInt("req_code") != reqCode && item.optLong("trigger_ms") > System.currentTimeMillis() - 60_000L) {
                    nextArr.put(item)
                }
            }
            nextArr.put(JSONObject().put("req_code", reqCode).put("hour", hour).put("minute", minute)
                .put("hm", hm).put("label", label).put("detail", detail).put("trigger_ms", triggerMs))
            file.writeText(nextArr.toString(2), StandardCharsets.UTF_8)
        }

        val f = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.ROOT)
        f.timeZone = TimeZone.getDefault()
        return JSONObject()
            .put("ok", true)
            .put("hour", hour)
            .put("minute", minute)
            .put("hm", hm)
            .put("label", label)
            .put("trigger_ms", triggerMs)
            .put("local", f.format(Date(triggerMs)))
            .put("next_alarm", nextAlarm(ctx).opt("next"))
    }

    /** 清掉一个 App 的后台进程（它已经不在前台时才清得掉；「关掉这个 App」先回桌面再清）。 */
    fun killBackground(ctx: Context, pkg: String): JSONObject {
        ctx.getSystemService(ActivityManager::class.java)!!.killBackgroundProcesses(pkg)
        return JSONObject().put("ok", true).put("package", pkg)
    }

    /**
     * 打开一个意图（和 adb shell am start 一样，作品里 L0 的直达入口走这里）：action、data、pkg、component，
     * extras 是 [[类型, 键, 值], ...]（类型 s 字符串、i 整数、l 长整数、b 真假），都加 NEW_TASK。
     */
    fun intent(ctx: Context, req: JSONObject): JSONObject {
        val intent = Intent()
        if (req.optString("action").isNotEmpty()) {
            intent.action = req.optString("action")
        }
        if (req.optString("data").isNotEmpty()) {
            intent.data = Uri.parse(req.optString("data"))
        }
        if (req.optString("pkg").isNotEmpty()) {
            intent.setPackage(req.optString("pkg"))
        }
        if (req.optString("component").isNotEmpty()) {
            val cn = ComponentName.unflattenFromString(req.optString("component"))
                ?: return JSONObject().put("ok", false).put("error", "入口写得不对")
            intent.component = cn
        }
        val ex = req.optJSONArray("extras")
        if (ex != null) {
            for (i in 0 until ex.length()) {
                val e = ex.getJSONArray(i)
                val type = e.getString(0)
                val key = e.getString(1)
                when (type) {
                    "i" -> intent.putExtra(key, e.getInt(2))
                    "l" -> intent.putExtra(key, e.getLong(2))
                    "b" -> intent.putExtra(key, e.getBoolean(2))
                    else -> intent.putExtra(key, e.getString(2))
                }
            }
        }
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or flags(req))
        return try {
            ctx.startActivity(intent)
            JSONObject().put("ok", true)
        } catch (e: RuntimeException) {   // 没有能接这个意图的界面、没权限
            JSONObject().put("ok", false).put("error", e.toString())
        }
    }

    // ---------------------------------------------------------------- 媒体会话、日历（10/29～10/31：L0 搬进手机，代替 adb 的 dumpsys media_session、content query/insert）

    /**
     * 媒体会话：[{package, state, title}]，state 是 PlaybackState 的（3 在放、2 暂停、1 停了、0 没有）。系统认为最要紧的排在前面
     * （媒体键发给它）。要「通知使用权」（MediaListener），没给回 ok=false、error=no_permission，调用的地方交给模型看屏幕。
     */
    fun mediaSessions(ctx: Context): JSONObject {
        if (!MediaListener.granted(ctx)) return JSONObject().put("ok", false).put("error", "no_permission")
        val msm = ctx.getSystemService(android.media.session.MediaSessionManager::class.java)!!
        val list = try {
            msm.getActiveSessions(MediaListener.component(ctx))
        } catch (e: SecurityException) {
            return JSONObject().put("ok", false).put("error", "no_permission")
        }
        val out = JSONArray()
        for (c in list) {
            val title = c.metadata?.description?.title?.toString()
                ?: c.metadata?.getString(android.media.MediaMetadata.METADATA_KEY_TITLE) ?: ""
            out.put(JSONObject().put("package", c.packageName).put("state", c.playbackState?.state ?: JSONObject.NULL).put("title", title))
        }
        return JSONObject().put("ok", true).put("sessions", out)
    }

    /**
     * 日历：op=add 往本机日历（账户类型 LOCAL、看得见的那个）里记一条日程，带一条到点提醒（和用日历 App 建的一样）：
     * {title, start_ms, end_ms, tz, reminder_min}。同一时刻已经有同名的就不再记（existed=true）。
     * 要日历权限（设置页上点「允许」，系统弹框你点）；没给回 error=no_permission，找不到本机日历回 no_local_calendar。
     */
    fun calendar(ctx: Context, req: JSONObject): JSONObject {
        val op = req.optString("op", "add")
        val needPerms = if (op == "list") listOf(android.Manifest.permission.READ_CALENDAR)
        else listOf(android.Manifest.permission.READ_CALENDAR, android.Manifest.permission.WRITE_CALENDAR)
        val granted = needPerms.all { ctx.checkSelfPermission(it) == android.content.pm.PackageManager.PERMISSION_GRANTED }
        if (!granted) return JSONObject().put("ok", false).put("error", "no_permission")
        val cr = ctx.contentResolver
        if (op == "list") {
            val start = req.getLong("start_ms")
            val end = req.getLong("end_ms")
            val uriBuilder = CalendarContract.Instances.CONTENT_URI.buildUpon()
            android.content.ContentUris.appendId(uriBuilder, start)
            android.content.ContentUris.appendId(uriBuilder, end)
            val projection = arrayOf(
                CalendarContract.Instances.EVENT_ID,
                CalendarContract.Instances.TITLE,
                CalendarContract.Instances.EVENT_LOCATION,
                CalendarContract.Instances.DESCRIPTION,
                CalendarContract.Instances.BEGIN,
                CalendarContract.Instances.END,
            )
            val events = JSONArray()
            cr.query(uriBuilder.build(), projection, null, null, "${CalendarContract.Instances.BEGIN} ASC")?.use { c ->
                while (c.moveToNext()) {
                    events.put(JSONObject()
                        .put("id", c.getLong(0))
                        .put("title", c.getString(1) ?: "")
                        .put("location", c.getString(2) ?: "")
                        .put("description", c.getString(3) ?: "")
                        .put("begin", c.getLong(4))
                        .put("end", c.getLong(5)))
                }
            }
            return JSONObject().put("ok", true).put("events", events)
        }
        if (op != "add") return JSONObject().put("ok", false).put("error", "不认得的 op：$op")
        val cal = cr.query(CalendarContract.Calendars.CONTENT_URI, arrayOf(CalendarContract.Calendars._ID), "${CalendarContract.Calendars.ACCOUNT_TYPE}=? AND ${CalendarContract.Calendars.VISIBLE}=1",
            arrayOf(CalendarContract.ACCOUNT_TYPE_LOCAL), null)?.use { if (it.moveToFirst()) it.getLong(0) else null }
            ?: return JSONObject().put("ok", false).put("error", "no_local_calendar")
        val title = req.getString("title")
        val start = req.getLong("start_ms")
        val end = req.optLong("end_ms", start + 3600_000)
        val same = cr.query(CalendarContract.Events.CONTENT_URI, arrayOf(CalendarContract.Events._ID), "${CalendarContract.Events.TITLE}=? AND ${CalendarContract.Events.DTSTART}=? AND ${CalendarContract.Events.DELETED}=0",
            arrayOf(title, start.toString()), null)?.use { if (it.moveToFirst()) it.getLong(0) else null }
        if (same != null) return JSONObject().put("ok", true).put("existed", true).put("id", same).put("calendar", cal)
        val v = android.content.ContentValues().apply {
            put(CalendarContract.Events.CALENDAR_ID, cal)
            put(CalendarContract.Events.TITLE, title)
            val loc = req.optString("location", "").trim()
            if (loc.isNotEmpty()) put(CalendarContract.Events.EVENT_LOCATION, loc)
            put(CalendarContract.Events.DTSTART, start)
            put(CalendarContract.Events.DTEND, end)
            put(CalendarContract.Events.EVENT_TIMEZONE, req.optString("tz", "Asia/Shanghai"))
            put(CalendarContract.Events.HAS_ALARM, 1)
        }
        val id = cr.insert(CalendarContract.Events.CONTENT_URI, v)?.lastPathSegment?.toLongOrNull()
            ?: return JSONObject().put("ok", false).put("error", "没写进去")
        val rem = android.content.ContentValues().apply {
            put(CalendarContract.Reminders.EVENT_ID, id)
            put(CalendarContract.Reminders.MINUTES, req.optInt("reminder_min", 0))
            put(CalendarContract.Reminders.METHOD, CalendarContract.Reminders.METHOD_ALERT)
        }
        val reminder = cr.insert(CalendarContract.Reminders.CONTENT_URI, rem) != null
        val back = cr.query(CalendarContract.Events.CONTENT_URI, arrayOf(CalendarContract.Events._ID), "${CalendarContract.Events._ID}=?", arrayOf(id.toString()), null)?.use { it.count } ?: 0
        return JSONObject().put("ok", back > 0).put("existed", false).put("id", id).put("reminder", reminder).put("calendar", cal)
            .apply { if (back == 0) put("error", "写了读不回来") }
    }
}
