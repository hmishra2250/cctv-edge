package dev.cctvedge.android;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.Color;
import android.net.Uri;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayInputStream;

/** Private dashboard client. Authentication remains with the configured server. */
public final class MainActivity extends Activity {
    private WebView browser;
    private String origin;
    private boolean pageFailed;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        origin = getPreferences(MODE_PRIVATE).getString("origin", "");
        if (origin.isEmpty()) showSetup(); else openDashboard();
    }

    private LinearLayout column() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(24, 24, 24, 16);
        layout.setBackgroundColor(Color.rgb(245, 247, 250));
        return layout;
    }

    private void closeBrowser() {
        if (browser != null) {
            browser.stopLoading();
            browser.destroy();
            browser = null;
        }
    }

    private void showSetup() {
        closeBrowser();
        LinearLayout layout = column();
        TextView title = new TextView(this);
        title.setText("CCTV Edge");
        title.setTextSize(28);
        layout.addView(title);
        TextView help = new TextView(this);
        help.setText("Connect to your private camera dashboard. Use its HTTPS address and keep Tailscale connected when away from home. Sign in with your dashboard account after connecting.");
        help.setPadding(0, 16, 0, 16);
        layout.addView(help);
        EditText address = new EditText(this);
        address.setSingleLine(true);
        address.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_URI);
        address.setHint("https://your-edge-server.ts.net");
        address.setContentDescription("Dashboard server address");
        address.setText(origin);
        layout.addView(address);
        TextView feedback = new TextView(this);
        feedback.setTextColor(Color.rgb(160, 30, 30));
        Button connect = new Button(this);
        connect.setText("Connect");
        connect.setOnClickListener(view -> {
            try {
                String nextOrigin = OriginPolicy.normalize(address.getText().toString());
                if (!nextOrigin.equals(origin)) {
                    CookieManager.getInstance().removeAllCookies(null);
                    CookieManager.getInstance().flush();
                    android.webkit.WebStorage.getInstance().deleteAllData();
                }
                origin = nextOrigin;
                getPreferences(MODE_PRIVATE).edit().putString("origin", origin).apply();
                openDashboard();
            } catch (IllegalArgumentException error) {
                feedback.setText(error.getMessage());
            }
        });
        layout.addView(connect);
        layout.addView(feedback);
        setContentView(layout);
    }

    private void openDashboard() {
        try { origin = OriginPolicy.normalize(origin); }
        catch (IllegalArgumentException error) { showSetup(); return; }
        LinearLayout layout = column();
        LinearLayout toolbar = new LinearLayout(this);
        Button settings = new Button(this);
        settings.setText("Server");
        settings.setOnClickListener(view -> showSetup());
        toolbar.addView(settings);
        Button reload = new Button(this);
        reload.setText("Reload");
        reload.setOnClickListener(view -> browser.loadUrl(origin + "/"));
        toolbar.addView(reload);
        layout.addView(toolbar);
        TextView status = new TextView(this);
        status.setText("Connecting to " + Uri.parse(origin).getHost());
        layout.addView(status);
        browser = new WebView(this);
        WebSettings config = browser.getSettings();
        config.setJavaScriptEnabled(true);
        config.setDomStorageEnabled(true);
        config.setAllowFileAccess(false);
        config.setAllowContentAccess(false);
        config.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        config.setCacheMode(WebSettings.LOAD_NO_CACHE);
        config.setMediaPlaybackRequiresUserGesture(true);
        config.setSupportMultipleWindows(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(browser, false);
        browser.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest request) { request.deny(); }
        });
        browser.setWebViewClient(new WebViewClient() {
            @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                pageFailed = false;
                status.setVisibility(View.VISIBLE);
                status.setText("Connecting to " + Uri.parse(origin).getHost());
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !OriginPolicy.allows(origin, request.getUrl().toString());
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                String url = request.getUrl().toString();
                if (OriginPolicy.allows(origin, url)) return null;
                return new WebResourceResponse("text/plain", "utf-8", 403, "Blocked", java.util.Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, android.webkit.WebResourceError error) {
                if (request.isForMainFrame()) {
                    pageFailed = true;
                    status.setVisibility(View.VISIBLE);
                    status.setText("Cannot connect. Check the server address, HTTPS certificate and Tailscale, then tap Reload.");
                }
            }
            @Override public void onReceivedSslError(WebView view, android.webkit.SslErrorHandler handler, android.net.http.SslError error) {
                handler.cancel();
                pageFailed = true;
                status.setVisibility(View.VISIBLE);
                status.setText("The server certificate could not be verified. Check its HTTPS setup.");
            }
            @Override public void onPageFinished(WebView view, String url) {
                CookieManager.getInstance().flush();
                if (!pageFailed && OriginPolicy.allows(origin, url)) status.setVisibility(View.GONE);
            }
        });
        layout.addView(browser, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(layout);
        browser.loadUrl(origin + "/");
    }

    @Override public void onBackPressed() {
        if (browser != null && browser.canGoBack()) browser.goBack();
        else if (browser != null) showSetup();
        else super.onBackPressed();
    }
    @Override protected void onPause() {
        if (browser != null) browser.onPause();
        super.onPause();
    }
    @Override protected void onResume() {
        super.onResume();
        if (browser != null) browser.onResume();
    }
    @Override protected void onDestroy() { closeBrowser(); super.onDestroy(); }
}
