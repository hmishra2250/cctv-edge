import SwiftUI
import WebKit

struct DashboardBrowser: UIViewRepresentable {
    let origin: URL
    let reload: Int
    @Binding var message: String?

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.allowsInlineMediaPlayback = true
        configuration.mediaTypesRequiringUserActionForPlayback = .all
        configuration.defaultWebpagePreferences.allowsContentJavaScript = true
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = context.coordinator
        view.uiDelegate = context.coordinator
        view.allowsBackForwardNavigationGestures = true
        view.isOpaque = false
        context.coordinator.loadedOrigin = origin
        context.coordinator.loadedReload = reload
        view.load(URLRequest(url: origin, cachePolicy: .reloadIgnoringLocalCacheData))
        return view
    }

    func updateUIView(_ view: WKWebView, context: Context) {
        context.coordinator.parent = self
        if context.coordinator.loadedOrigin != origin || context.coordinator.loadedReload != reload {
            context.coordinator.loadedOrigin = origin
            context.coordinator.loadedReload = reload
            view.load(URLRequest(url: origin, cachePolicy: .reloadIgnoringLocalCacheData))
        }
    }

    static func dismantleUIView(_ view: WKWebView, coordinator: Coordinator) {
        view.stopLoading()
        view.navigationDelegate = nil
        view.uiDelegate = nil
    }

    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        var parent: DashboardBrowser
        var loadedOrigin: URL?
        var loadedReload = 0

        init(_ parent: DashboardBrowser) { self.parent = parent }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let destination = action.request.url,
                  OriginPolicy.allows(origin: parent.origin, destination: destination),
                  action.targetFrame != nil else {
                decisionHandler(.cancel)
                return
            }
            decisionHandler(.allow)
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                     withError error: Error) { showConnectionFailure(error) }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!,
                     withError error: Error) { showConnectionFailure(error) }

        private func showConnectionFailure(_ error: Error) {
            if (error as NSError).code == NSURLErrorCancelled { return }
            parent.message = "Cannot connect. Check the HTTPS server address, its certificate and Tailscale, then tap Reload."
        }

        func webView(_ webView: WKWebView, didReceive challenge: URLAuthenticationChallenge,
                     completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            completionHandler(.performDefaultHandling, nil)
        }

        func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                     initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                     decisionHandler: @escaping (WKPermissionDecision) -> Void) {
            decisionHandler(.deny)
        }
    }
}
