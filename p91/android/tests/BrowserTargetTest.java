package vn.quoctuan.piconnect;

/** Host-only URL validation. No intents or network calls. */
public final class BrowserTargetTest {
    public static void main(String[] args) {
        String[] good = {
            "https://www.google.com/search?tbm=vid&q=Pi+3",
            "https://www.google.com/search?tbm=isch&q=%E1%BA%A3nh",
            "https://example.test:8443/x?a=1&b=2#local",
            "http://192.168.1.80:8080/view",
            "http://10.0.0.9/",
            "http://printer.local/",
            "http://[fd00::1]/",
            "https://xn--bcher-kva.example/"
        };
        String[] bad = {
            null, "", "http://", "https:///bad", "https:relative", "//example.test",
            "http://example.test:0/", "https://example.test:70000/", "http://example.test:/",
            "content://devices", "file:///tmp/demo", "intent://example", "javascript:demo()",
            "data:text/html,test", "ftp://example.test", "https://name:token@example.test/",
            "http://@example.test/", "https://example.test\\bad", "https://example.test/\n",
            "https://example.test/%", "http://example.test:invalid/", "http://a%2fb/",
            "https://example.test/" + new String(new char[8192]).replace('\0','a')
        };
        for (String value : good)
            if (!value.equals(BrowserTarget.checked(value))) throw new AssertionError("Valid site rejected");
        for (String value : bad)
            if (BrowserTarget.checked(value) != null) throw new AssertionError("Invalid site accepted");
        System.out.println("PASS browser URL validation, " + good.length + " valid public and LAN URLs, "
                + bad.length + " rejected malformed or non-HTTP(S) inputs");
    }
}
