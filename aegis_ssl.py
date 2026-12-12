"""
aegis_ssl.py — Certificados confiáveis para downloads do AEGIS

Problema: bibliotecas Python (yt-dlp, pip, requests) usam o pacote de certificados
`certifi`, que não inclui os certificados raiz instalados no Windows (por exemplo,
os que um antivírus usa para inspecionar HTTPS). Resultado: CERTIFICATE_VERIFY_FAILED.

Solução: um arquivo com os certificados do certifi + os raiz do Windows, usado pelo
processo do AEGIS. A verificação de certificado continua LIGADA; só passamos a
confiar também no que o próprio Windows já confia.
"""
import os
import ssl

PASTA = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "aegis")
ARQUIVO = os.path.join(PASTA, "ca-bundle.pem")


def _certificados_windows():
    pems = []
    if not hasattr(ssl, "enum_certificates"):  # fora do Windows
        return pems
    for loja in ("ROOT", "CA"):
        try:
            for cert, codificacao, _ in ssl.enum_certificates(loja):
                if codificacao == "x509_asn":
                    pems.append(ssl.DER_cert_to_PEM_cert(cert))
        except Exception:
            pass
    return pems


def preparar():
    """Gera o pacote de certificados (uma vez por execução) e aponta as bibliotecas para ele."""
    try:
        os.makedirs(PASTA, exist_ok=True)
        partes = []
        try:
            import certifi
            with open(certifi.where(), encoding="utf-8") as f:
                partes.append(f.read())
        except Exception:
            pass
        partes.extend(_certificados_windows())
        if not partes:
            return None
        with open(ARQUIVO, "w", encoding="utf-8") as f:
            f.write("\n".join(partes))
        for var in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE"):
            os.environ.setdefault(var, ARQUIVO)
        return ARQUIVO
    except Exception:
        return None


def contexto():
    """Contexto SSL padrão (verificação ligada) que também confia nos certificados do Windows."""
    ctx = ssl.create_default_context()
    if os.path.exists(ARQUIVO):
        ctx.load_verify_locations(ARQUIVO)
    return ctx
