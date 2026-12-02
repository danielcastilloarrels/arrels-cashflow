# ARRELS Cash Flow — Instrucciones

## Arrancar en tu ordenador (primera vez)

```bash
# 1. Instalar dependencias (una sola vez)
pip install -r requirements.txt

# 2. Arrancar la app
streamlit run app.py
```

Se abre automáticamente en el navegador en http://localhost:8501

---

## Compartir datos con otra oficina (Google Drive)

1. Crea una carpeta en Google Drive llamada `arrels-cashflow-data`
2. Compártela con la otra persona
3. Instala Google Drive en ambos ordenadores (se sincroniza como carpeta local)
4. En el archivo `utils/data.py`, cambia la línea:
   ```python
   DATA_DIR = Path(__file__).parent.parent / "data"
   ```
   por la ruta de tu carpeta sincronizada, por ejemplo:
   ```python
   DATA_DIR = Path("/Users/daniel/Google Drive/arrels-cashflow-data")
   ```
5. La otra persona hace lo mismo con su ruta de Google Drive
6. Ahora ambos ven los mismos datos al abrir la app

---

## Publicar en Streamlit Cloud (URL pública gratuita)

1. Crear cuenta en github.com (gratuita)
2. Crear repositorio nuevo llamado `arrels-cashflow`
3. Subir todos los archivos de esta carpeta al repositorio
4. Ir a share.streamlit.io → "New app"
5. Conectar el repositorio → seleccionar `app.py` como archivo principal
6. Hacer clic en "Deploy"
7. En ~2 minutos tienes una URL del tipo `arrels-cashflow.streamlit.app`

Para los datos: en Streamlit Cloud los datos se guardan en la nube del servidor.
Si quieres que los datos persistan entre sesiones, usa Google Sheets como
base de datos (consultar con Claude para configurarlo).

---

## Estructura de archivos

```
arrels-cashflow/
├── app.py                    ← Dashboard principal
├── requirements.txt          ← Dependencias Python
├── .streamlit/config.toml    ← Tema visual
├── data/                     ← Datos CSV (apuntar a Google Drive)
│   ├── receivables.csv       ← Facturas de cobro (AR)
│   ├── payables.csv          ← Facturas de pago (AP)
│   └── confirming.csv        ← Operaciones de confirming
├── pages/
│   ├── 1_Cobros.py           ← Gestión de cobros
│   ├── 2_Pagos.py            ← Gestión de pagos
│   ├── 3_Prevision.py        ← Previsión 24 semanas
│   └── 4_Financiacion.py     ← Confirming
└── utils/
    ├── data.py               ← Lógica de datos y cálculos
    └── styles.py             ← Estilos visuales
```
