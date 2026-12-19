import dev.cctvedge.android.OriginPolicy;

public class OriginPolicyTest {
    public static void main(String[] args) {
        equal("https://edge.example", OriginPolicy.normalize(" HTTPS://EDGE.example:443/ "));
        equal("https://edge.example:8443", OriginPolicy.normalize("https://edge.example:8443"));
        for (String invalid : new String[]{"http://edge.example", "javascript:alert(1)", "file:///etc/passwd", "https://user:pass@edge.example", "https://edge.example/path", "https://edge.example?key=secret", "https://edge.example#fragment", "https://edge.example:0", "https://edge.example:65536", "https:///missing", "https://edge.example\\@evil.example"}) {
            try { OriginPolicy.normalize(invalid); throw new AssertionError("Accepted " + invalid); }
            catch (IllegalArgumentException expected) { }
        }
        if (!OriginPolicy.allows("https://edge.example", "https://EDGE.example:443/api/events?after=1")) throw new AssertionError("Same origin rejected");
        for (String denied : new String[]{"https://evil.example/", "https://edge.example.evil.example/", "https://edge.example:8443/", "http://edge.example/", "https://user@edge.example/", "data:text/html,hello", "intent://other"}) {
            if (OriginPolicy.allows("https://edge.example", denied)) throw new AssertionError("Allowed " + denied);
        }
        System.out.println("Origin policy tests passed");
    }
    private static void equal(String expected, String actual) {
        if (!expected.equals(actual)) throw new AssertionError(actual);
    }
}
