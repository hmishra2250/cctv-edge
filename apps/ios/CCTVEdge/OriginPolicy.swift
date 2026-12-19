import Foundation

/// A dashboard address contains only an HTTPS scheme, host and optional port.
enum OriginPolicy {
    enum ValidationError: LocalizedError {
        case invalid
        var errorDescription: String? {
            "Enter an HTTPS server address without a path, credentials or query."
        }
    }

    static func normalize(_ input: String) throws -> URL {
        let text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.contains("\\"),
              var value = URLComponents(string: text),
              value.scheme?.lowercased() == "https",
              let host = value.host, !host.isEmpty,
              !host.contains(where: { $0.isWhitespace }),
              value.user == nil, value.password == nil,
              value.query == nil, value.fragment == nil,
              value.percentEncodedPath.isEmpty || value.percentEncodedPath == "/",
              value.port == nil || (1...65535).contains(value.port!) else {
            throw ValidationError.invalid
        }
        value.scheme = "https"
        value.host = host.lowercased()
        value.port = value.port == 443 ? nil : value.port
        value.path = ""
        guard let url = value.url else { throw ValidationError.invalid }
        return url
    }

    static func allows(origin: URL, destination: URL) -> Bool {
        guard var value = URLComponents(url: destination, resolvingAgainstBaseURL: false),
              value.user == nil, value.password == nil else { return false }
        value.path = ""
        value.query = nil
        value.fragment = nil
        guard let requestOrigin = try? normalize(value.string ?? ""),
              let expected = try? normalize(origin.absoluteString) else { return false }
        return requestOrigin == expected
    }
}
