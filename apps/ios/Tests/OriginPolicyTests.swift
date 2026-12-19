import Foundation

@main
struct OriginPolicyTests {
    static func main() throws {
        let origin = try OriginPolicy.normalize(" HTTPS://EDGE.example:443/ ")
        precondition(origin.absoluteString == "https://edge.example")
        let customPort = try OriginPolicy.normalize("https://edge.example:8443")
        precondition(customPort.absoluteString == "https://edge.example:8443")
        for input in ["http://edge.example", "javascript:alert(1)", "file:///etc/passwd", "https://user:pass@edge.example", "https://edge.example/path", "https://edge.example?token=secret", "https://edge.example#fragment", "https://edge.example:0", "https://edge.example:65536", "https:///missing", "https://edge.example\\@evil.example", "https://"] {
            do {
                _ = try OriginPolicy.normalize(input)
                fatalError("Accepted invalid origin")
            } catch OriginPolicy.ValidationError.invalid { }
        }
        precondition(OriginPolicy.allows(origin: origin, destination: URL(string: "https://EDGE.example:443/api/events?after=1")!))
        for input in ["https://evil.example/", "https://edge.example.evil.example/", "https://edge.example:8443/", "http://edge.example/", "https://user@edge.example/", "data:text/html,hello", "mailto:other@example.com"] {
            precondition(!OriginPolicy.allows(origin: origin, destination: URL(string: input)!))
        }
        print("Origin policy tests passed")
    }
}
