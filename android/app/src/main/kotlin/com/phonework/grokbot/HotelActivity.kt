package com.phonework.grokbot

import android.app.Activity
import android.os.Bundle
import android.view.View
import android.webkit.*
import android.widget.*
import java.net.URI

// Separate renderer: never attach the Capacitor bridge to provider content.
class HotelActivity : Activity() {
    companion object {
        fun allowed(url: String, initial: Boolean = false) = runCatching {
            val u = URI(url)
            u.scheme == "https" && u.rawUserInfo == null && u.port == -1 &&
                u.host in setOf("hk.trip.com", "www.trip.com", "m.trip.com") &&
                (!initial || (u.host == "hk.trip.com" && u.path in setOf("/hotels/detail/", "/hotels/list", "/hotels/list/searchresults")))
        }.getOrDefault(false)
    }

    private var page: WebView? = null

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        val url = intent.getStringExtra("url").orEmpty()
        if (!allowed(url, true)) return finish()
        val pad = (12 * resources.displayMetrics.density).toInt()
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(-1)
            setOnApplyWindowInsetsListener { v, insets ->
                val bars = insets.getInsets(android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.displayCutout())
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
                insets
            }
        }
        val bar = LinearLayout(this)
        fun action(label: String, click: () -> Unit) = TextView(this).apply {
            text = label
            textSize = 16f
            setTextColor(0xff007aff.toInt())
            setPadding(pad, pad, pad, pad)
            setOnClickListener { click() }
        }
        bar.addView(action("‹ 返回聊天") { finish() })
        bar.addView(TextView(this).apply {
            text = "Trip.com"
            gravity = android.view.Gravity.CENTER
            setTextColor(0xff202124.toInt())
            textSize = 16f
        }, LinearLayout.LayoutParams(0, -2, 1f))
        bar.addView(action("重新加载") { page?.loadUrl(url) })
        root.addView(bar)
        val summary = intent.getStringExtra("summary").orEmpty()
        if (summary.isNotBlank()) root.addView(TextView(this).apply {
            text = summary
            setTextColor(0xff334155.toInt())
            setBackgroundColor(0xfff2f6fc.toInt())
            setPadding(pad, pad/2, pad, pad/2)
            maxLines = 3
        })
        val progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal)
        root.addView(progress, -1, 6)
        val status = TextView(this).apply {
            setTextColor(0xff475569.toInt())
            setPadding(pad,pad,pad,pad)
            visibility = View.GONE
        }
        root.addView(status)
        val web = WebView(this)
        page = web
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
        }
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false)
        web.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(view: WebView, value: Int) {
                progress.progress = value
                progress.visibility = if (value < 100) View.VISIBLE else View.INVISIBLE
            }
        }
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val blocked = !allowed(request.url.toString())
                if (blocked && request.isForMainFrame)
                    Toast.makeText(this@HotelActivity, "已阻止跳转至其他应用或网站", Toast.LENGTH_SHORT).show()
                return blocked
            }
            override fun onPageStarted(view: WebView, url: String, icon: android.graphics.Bitmap?) {
                status.visibility = View.GONE
            }
            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) {
                    status.text = "暂时无法加载酒店页面，请检查网络后重新加载"
                    status.visibility = View.VISIBLE
                }
            }
        }
        root.addView(web, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(root)
        web.loadUrl(url)
    }

    override fun onDestroy() {
        page?.let { (it.parent as? LinearLayout)?.removeView(it); it.destroy() }
        super.onDestroy()
    }
}
