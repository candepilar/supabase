# -*- coding: utf-8 -*-
import base64
import io
from pypdf import PdfReader
from docx import Document


def extraer_texto_cv(cv_archivo, cv_tipo):
    """cv_archivo es un data URL base64 (data:<mime>;base64,<...>).
    Devuelve texto plano extraído, o '' si no se pudo procesar (incluye
    .doc legacy, que python-docx no soporta — solo .docx)."""
    if not cv_archivo:
        return ''
    try:
        _, b64 = cv_archivo.split(',', 1) if ',' in cv_archivo else ('', cv_archivo)
        contenido = base64.b64decode(b64)
    except Exception:
        return ''

    tipo = (cv_tipo or '').lower()
    try:
        if 'pdf' in tipo:
            lector = PdfReader(io.BytesIO(contenido))
            return '\n'.join(pagina.extract_text() or '' for pagina in lector.pages).strip()
        if 'wordprocessingml' in tipo or tipo.endswith('docx'):
            doc = Document(io.BytesIO(contenido))
            return '\n'.join(p.text for p in doc.paragraphs).strip()
    except Exception:
        return ''
    return ''
