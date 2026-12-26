# Signing the release binaries

| Platform | What is applied | Removes the OS warning? | Needs setup? |
|---|---|---|---|
| Windows | **Authenticode** signature via [SignPath Foundation](https://signpath.org/) (free for open source) | Yes - "Unknown publisher" becomes the verified publisher. SmartScreen reputation then builds up for that certificate. | **Yes**, one-time (below) |
| Windows | Version resource (`scripts/gen_version_file.py`): product, company, version in *Properties > Details* | No - cosmetic only | No |
| Windows, Linux x64/arm64 (macOS when enabled) | **Sigstore** keyless signature (`<binary>.sigstore.json` release asset) and a GitHub build-provenance attestation | No - proves origin only; Windows/macOS do not consult Sigstore | No |

Linux has no OS-level code-signing prompt, so Sigstore is the right level there. macOS Gatekeeper trust needs an
Apple Developer ID and notarization (a paid Apple account), which is not free; macOS builds are also currently
disabled in the matrix.

## One-time SignPath setup (Windows)
1. Apply at <https://signpath.org/> for the Foundation (open-source) programme and create the project, a
   signing policy and an artifact configuration that signs `pkscreenercli.exe` inside the uploaded zip.
2. In the GitHub repository add the **secret** `SIGNPATH_API_TOKEN` and the **variable**
   `SIGNPATH_ORGANIZATION_ID`. Optionally set the variables `SIGNPATH_PROJECT_SLUG` (default `PKScreener`),
   `SIGNPATH_SIGNING_POLICY_SLUG` (default `release-signing`) and `SIGNPATH_ARTIFACT_CONFIGURATION_SLUG`
   (default `initial`) if your slugs differ.
3. Until both the secret and the organization variable exist the signing steps are skipped and the build
   stays unsigned; nothing else changes.

## Verifying
```bash
cosign verify-blob --bundle pkscreenercli_x64.bin.sigstore.json \
  --certificate-identity-regexp 'https://github.com/pkjmesra/PKScreener/.*' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com pkscreenercli_x64.bin
gh attestation verify pkscreenercli_x64.bin --repo pkjmesra/PKScreener
```
