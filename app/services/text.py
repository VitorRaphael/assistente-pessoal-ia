"""Normalização de texto em português para reconhecer pedidos (minúsculas, sem acento, espaços únicos)."""
import re
import unicodedata


def normalize(text: str) -> str:
    plain = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^\w#(),.:/@+-]", " ", plain.lower())).strip()
