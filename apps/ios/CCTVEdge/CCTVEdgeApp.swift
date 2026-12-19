import SwiftUI
import WebKit

@main
struct CCTVEdgeApp: App {
    var body: some Scene {
        WindowGroup { DashboardView() }
    }
}

struct DashboardView: View {
    @AppStorage("dashboardOrigin") private var savedOrigin = ""
    @State private var editing = false
    @State private var address = ""
    @State private var message: String?
    @State private var reload = 0
    @State private var connecting = false

    private var origin: URL? { try? OriginPolicy.normalize(savedOrigin) }

    var body: some View {
        NavigationStack {
            Group {
                if let origin, !editing {
                    VStack(spacing: 0) {
                        if let message {
                            Text(message)
                                .font(.footnote)
                                .foregroundStyle(.red)
                                .padding()
                                .frame(maxWidth: .infinity, alignment: .leading)
                        }
                        DashboardBrowser(origin: origin, reload: reload, message: $message)
                    }
                    .toolbar {
                        ToolbarItem(placement: .navigationBarLeading) {
                            Button("Server") {
                                address = savedOrigin
                                message = nil
                                editing = true
                            }
                        }
                        ToolbarItem(placement: .navigationBarTrailing) {
                            Button {
                                message = nil
                                reload += 1
                            } label: {
                                Label("Reload", systemImage: "arrow.clockwise")
                            }
                        }
                    }
                } else {
                    Form {
                        Section {
                            Text("Connect to your private camera dashboard. Keep Tailscale connected when away from home, then sign in with your dashboard account.")
                                .foregroundStyle(.secondary)
                            TextField("https://your-edge-server.ts.net", text: $address)
                                .textContentType(.URL)
                                .keyboardType(.URL)
                                .textInputAutocapitalization(.never)
                                .autocorrectionDisabled()
                                .accessibilityLabel("Dashboard server address")
                            Button(connecting ? "Connecting…" : "Connect", action: connect)
                                .disabled(connecting)
                            if origin != nil {
                                Button("Cancel") {
                                    editing = false
                                    message = nil
                                }
                            }
                        } header: {
                            Text("Server address")
                        } footer: {
                            Text("Use a trusted HTTPS certificate. Camera and recorder passwords stay on your server.")
                        }
                        if let message {
                            Section { Text(message).foregroundStyle(.red) }
                        }
                    }
                }
            }
            .navigationTitle("CCTV Edge")
            .navigationBarTitleDisplayMode(.inline)
        }
        .onAppear { address = savedOrigin }
    }

    private func connect() {
        do {
            let nextOrigin = try OriginPolicy.normalize(address)
            message = nil
            if nextOrigin.absoluteString == savedOrigin {
                editing = false
                return
            }
            connecting = true
            // Clear the previous server's session before navigating to a different server.
            WKWebsiteDataStore.default().removeData(
                ofTypes: WKWebsiteDataStore.allWebsiteDataTypes(), since: .distantPast
            ) {
                savedOrigin = nextOrigin.absoluteString
                address = savedOrigin
                connecting = false
                editing = false
            }
        } catch {
            message = error.localizedDescription
        }
    }
}
