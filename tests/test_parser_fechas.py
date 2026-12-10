# -*- coding: utf-8 -*-
"""El parser toma la fecha real de cada mensaje del export de WhatsApp."""
from datetime import datetime

import parser_whatsapp as pw


def test_fecha_de_linea_entiende_iphone_y_android():
    assert pw.fecha_de_linea('[3/10/26, 12:05:00 a. m.] X: hola').hour == 0
    assert pw.fecha_de_linea('[3/10/26, 12:05:00 p. m.] X: hola').hour == 12
    assert pw.fecha_de_linea('20/8/26, 21:42 - Ana: hola') == datetime.fromisoformat('2026-08-20T21:42:00-03:00')
    assert pw.fecha_de_linea('texto suelto') is None
