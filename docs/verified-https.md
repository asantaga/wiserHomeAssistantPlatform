# Set up verified HTTPS for a Wiser hub

If your Gen 2 hub presents a self-signed certificate, use its SHA-256 fingerprint to tell Home Assistant which certificate to trust. Obtain the fingerprint by connecting directly to your hub from a device on your trusted local network. Confirm the hub's local IP address in your router before you run the command.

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

For an existing hub, **Connection Security** is available on Gen 2 hubs running firmware 4.42.22 or later. If verified HTTPS is already enabled, the option stays available so you can update the fingerprint when the hub is offline.

1. Go to **Settings → Devices & services → Wiser** and select **Configure** for your hub.
2. Open **Connection Security** and turn on **Require verified HTTPS**.
3. Paste the fingerprint into **SHA-256 certificate fingerprint** and save. Home Assistant checks the connection before applying the settings.

If the hub's fingerprint changes, confirm the identity of the hub and the reason for the certificate change before replacing the saved fingerprint.
