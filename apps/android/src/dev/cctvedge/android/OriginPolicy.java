package dev.cctvedge.android;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Locale;

/** Only a single HTTPS server origin may receive app requests. */
public final class OriginPolicy {
    private OriginPolicy() {}

    public static String normalize(String input) {
        try {
            URI value = new URI(input.trim());
            int port = value.getPort();
            if (!"https".equalsIgnoreCase(value.getScheme()) || value.getHost() == null
                    || value.getRawUserInfo() != null || value.getRawQuery() != null
                    || value.getRawFragment() != null || (port != -1 && (port < 1 || port > 65535))
                    || !(value.getRawPath() == null || value.getRawPath().isEmpty() || "/".equals(value.getRawPath()))) {
                throw new IllegalArgumentException("Enter an HTTPS server address without a path or credentials.");
            }
            return new URI("https", null, value.getHost().toLowerCase(Locale.ROOT),
                    port == 443 ? -1 : port, null, null, null).toASCIIString();
        } catch (URISyntaxException | NullPointerException error) {
            throw new IllegalArgumentException("Enter a valid HTTPS server address.");
        }
    }

    public static boolean allows(String origin, String url) {
        try {
            URI value = new URI(url);
            if (value.getRawUserInfo() != null || value.getHost() == null) return false;
            String requested = new URI(value.getScheme(), null, value.getHost(), value.getPort(), null, null, null).toString();
            return normalize(origin).equals(normalize(requested));
        } catch (IllegalArgumentException | URISyntaxException error) {
            return false;
        }
    }
}
