package vn.quoctuan.piconnect;

import java.net.URI;
import java.net.URISyntaxException;

/** Validate a normalized URL from the local launcher, including private LAN sites. */
final class BrowserTarget {
    private BrowserTarget() {}

    static String checked(String url) {
        if (url == null || url.isEmpty() || url.length() > 8192 || url.indexOf('\\') >= 0) return null;
        try {
            URI uri = new URI(url).parseServerAuthority();
            String scheme = uri.getScheme();
            if (!"https".equals(scheme) && !"http".equals(scheme)) return null;
            if (uri.isOpaque() || uri.getHost() == null || uri.getHost().isEmpty() ||
                    uri.getRawUserInfo() != null || uri.getRawAuthority().endsWith(":") ||
                    uri.getRawAuthority().contains("%") || uri.getPort() == 0 || uri.getPort() > 65535) return null;
            return uri.toASCIIString();
        } catch (URISyntaxException | IllegalArgumentException invalid) {
            return null;
        }
    }
}
