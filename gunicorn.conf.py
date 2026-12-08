"""
Configurazione di gunicorn (letta da sola all'avvio, nessuna modifica al
comando di avvio su Render).

Il log di accesso predefinito scrive la richiesta intera, query string
compresa (%(r)s). Per /posizione la query contiene il token del telefono e le
coordinate: qui usiamo %(U)s, che è solo il percorso senza query string.
Il log resta utile (si vedono i 401 e i 200) senza esporre token né posizioni.
"""

access_log_format = '%(h)s "%(m)s %(U)s" %(s)s %(b)s "%(a)s"'
