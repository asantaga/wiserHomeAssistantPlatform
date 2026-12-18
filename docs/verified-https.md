# Wiser connection security and verified HTTPS

## What is verified HTTPS?

Home Assistant communicates directly with the Wiser hub on your local network. Its requests include the Wiser hub secret used to authenticate to the hub.

HTTPS uses TLS to encrypt that traffic, including the hub secret, and prevent other devices on the network from reading or altering it. Certificate verification also confirms that Home Assistant is communicating with the intended hub. Encryption alone without certificate verification leaves the connection vulnerable to a device impersonating the hub.

When **Require verified HTTPS** is enabled, Home Assistant starts with HTTPS and verifies the hub certificate before sending its requests. A verification failure stops the connection, including subsequent retries.

Verified HTTPS is optional to preserve compatibility with older hubs. With the option disabled, Wiser retains its normal automatic HTTP/HTTPS connection behaviour without certificate verification. HTTP traffic, when used, is unencrypted.

## What is a certificate fingerprint?

A SHA-256 fingerprint is an identifier calculated from the hub's public TLS certificate. It consists of 64 hexadecimal digits and is often displayed with colons between pairs of digits.

If your Gen 2 hub presents a self-signed certificate, use its SHA-256 fingerprint to tell Home Assistant which certificate to trust. Obtain the fingerprint by connecting directly to your hub from a device on your trusted local network. Confirm the hub's local IP address in your router before you run the command.

The fingerprint is public certificate information and Home Assistant uses it to verify the hub's identity. The Wiser hub secret remains a separate credential. For a certificate issued by a certificate authority already trusted by the Home Assistant system, you can leave the fingerprint blank and use the system trust store. The certificate must also match the configured hub address or hostname in that mode.

## Which hubs support verified HTTPS?

The Connection Security option is available for existing Gen 2 hubs running firmware 4.42.22 or later. Older hubs and firmware may require the existing connection mode. If you enabled verified HTTPS previously, the option remains available so you can update the settings even when the hub is offline.

## Get the fingerprint

Replace `192.0.2.10` in the example for your operating system with your hub's local IP address. HTTPS normally uses port `443`. If your hub uses a custom HTTPS port, substitute that port.

### macOS and Linux

Open a terminal with OpenSSL installed and run:

```sh
openssl s_client -connect 192.0.2.10:443 </dev/null |
  openssl x509 -noout -sha256 -fingerprint
```

Copy the value after `Fingerprint=`. It contains 64 hexadecimal digits, usually separated into pairs by colons. OpenSSL may also report that the certificate is self-signed. The command reads the public certificate and uses no Wiser API key.

### Windows PowerShell

Open PowerShell and paste this block. It reads the hub's public certificate even when it is self-signed. The connection uses no Wiser API key and closes after reading the certificate. [Microsoft SslStream reference](https://learn.microsoft.com/en-us/dotnet/api/system.net.security.sslstream)

```powershell
$hubAddress = '192.0.2.10'
$httpsPort = 443
$client = [System.Net.Sockets.TcpClient]::new($hubAddress, $httpsPort)
try {
    $tls = [System.Net.Security.SslStream]::new(
        $client.GetStream(), $false, { $true }
    )
    try {
        $tls.AuthenticateAsClient($hubAddress)
        $sha256 = [System.Security.Cryptography.SHA256]::Create()
        try {
            $hash = $sha256.ComputeHash($tls.RemoteCertificate.GetRawCertData())
            [System.BitConverter]::ToString($hash).Replace('-', ':')
        } finally {
            $sha256.Dispose()
        }
    } finally {
        $tls.Dispose()
    }
} finally {
    $client.Dispose()
}
```

Copy the line of colon-separated hexadecimal pairs.

## Enable verified HTTPS in Home Assistant

### Existing hub

1. Go to **Settings → Devices & services → Wiser** and select **Configure** for your hub.
2. Open **Connection Security** and turn on **Require verified HTTPS**.
3. For a self-signed certificate, paste the fingerprint into **SHA-256 certificate fingerprint**. Digits can be entered with or without colon separators. Leave the field blank when using a certificate trusted by the Home Assistant system.
4. Select **Submit**. Home Assistant checks the connection before applying the settings.

If you have several Wiser hubs, configure each hub separately using its own certificate fingerprint. The normal HTTP port setting of 80 automatically maps to port 443 in verified HTTPS mode.

### New hub

When adding a Wiser integration or confirming a discovered hub, the setup form also includes **Require verified HTTPS** and **SHA-256 certificate fingerprint**. Enable the option and enter the appropriate fingerprint before completing setup to use verified HTTPS from the first authenticated connection.

## Troubleshooting

- If verification fails when enabling the option, check the hub address, HTTPS port, supported firmware, and fingerprint. Home Assistant keeps the previous settings if the connection test fails.
- If certificate verification fails with an empty fingerprint, check that the certificate is trusted by Home Assistant and matches the configured address. For a self-signed certificate, obtain and enter a trusted fingerprint instead.
- If verification stops working after a genuine certificate change, the hub may appear unavailable. Open **Connection Security**, obtain the replacement fingerprint using the steps above, and submit the updated settings.

If the hub's fingerprint changes, confirm the identity of the hub and the reason for the certificate change before replacing the saved fingerprint.
