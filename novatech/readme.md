# Pipeline — I+D y Transformación Digital en Europa

Pipeline de ingesta de datos para el TFM *"Evaluación del impacto de la inversión en I+D y la transformación digital en el rendimiento económico del sector TIC europeo"*.

Cada módulo de la capa `helpers/` está organizado en torno a las hipótesis del trabajo y expone un getter con un método público por cada dataset.

---

## Hipótesis

| ID | Nombre | Descripción |
|----|--------|-------------|
| H1 | `business_model_scalability` | Los modelos híbridos (producto + personalización) presentan mayor escalabilidad y margen que los modelos de desarrollo a medida. |
| H2 | `devops_cloud_impact` | La adopción de prácticas DevOps y cloud reduce el time-to-market de forma significativa. |
| H3 | `cybersecurity_retention` | La madurez en ciberseguridad mejora la retención de clientes enterprise. |
| H4 | `rd_effectiveness` | La inversión en I+D sin capacidades en gestión y arquitectura no correlaciona con crecimiento sostenido. |

---

## Estructura del proyecto

```
pipeline/
├── main.py                   # Orquestador: ejecuta la ingesta por hipótesis
├── readme.md                 # Este archivo
├── config/
│   └── setup.json            # Configuración central: fuentes, filtros, años, hipótesis
└── helpers/
    ├── request.py            # Cliente HTTP base con reintentos automáticos
    ├── eurostat_getter.py    # Getter Eurostat  →  H1, H2, H4
    ├── oecd_getter.py        # Getter OCDE      →  H4
    ├── fmp_getter.py         # Getter Financial Modeling Prep  →  H1, H3
    └── github_getter.py      # Getter GitHub API REST  →  H2
```

---

## Fuentes de datos

### Eurostat (`eurostat_getter.py`)
API REST JSON v1. Sin autenticación.

| Método | Dataset | Hipótesis |
|--------|---------|-----------|
| `get_h1_sector_output()` | `nama_10_a64` — Valor añadido bruto J62/J63 | H1 |
| `get_h2_cloud_adoption()` | `isoc_cicce_use` — Adopción de cloud por empresas | H2 |
| `get_h4_rd_industry()` | `rd_e_gerdind` — Gasto I+D sector J | H4 |
| `get_h4_sector_output()` | `nama_10_a64` — Valor añadido bruto sector J | H4 |
| `get_h4_ict_skills()` | `isoc_sks_itspt` — Dificultad para contratar especialistas TIC | H4 |

### OCDE (`oecd_getter.py`)
API SDMX-JSON. Sin autenticación.

| Método | Dataset | Hipótesis |
|--------|---------|-----------|
| `get_h4_education_skills()` | `education_skills` — Capital humano y nivel educativo | H4 |

### Financial Modeling Prep (`fmp_getter.py`)
API REST. Requiere clave de API.

| Método | Cobertura | Hipótesis |
|--------|-----------|-----------|
| `get_h1_product_companies()` | Income statements: SAP, Salesforce, Adobe | H1 |
| `get_h1_service_companies()` | Income statements: Capgemini, Atos, Accenture | H1 |
| `get_h3_financials()` | Income statements: CrowdStrike, Palo Alto, Fortinet, Zscaler, SentinelOne | H3 |

### GitHub REST API (`github_getter.py`)
API REST. Token opcional (aumenta rate limit de 60 a 5000 req/h).

| Método | Datos | Hipótesis |
|--------|-------|-----------|
| `get_h2_commit_activity(owner, repo)` | Actividad semanal de commits (52 semanas) | H2 |
| `get_h2_releases(owner, repo)` | Listado de releases con fechas | H2 |
| `get_h2_repo_traffic(owner, repo)` | Vistas y clones (requiere permiso de escritura) | H2 |

> **Nota:** ENISA y Statista no disponen de API pública. Sus datos (incidentes de seguridad, gasto en ciberseguridad para H3) se incorporarán como ficheros CSV/Excel en una etapa posterior.

---

## Configuración

Toda la configuración reside en `config/setup.json`:

- **`project.geo_scope`** — Países analizados: DE, FR, ES, NL, IT
- **`project.sector_focus`** — Sectores NACE: J61, J62, J63
- **`transformations.time_range`** — Período 2005–2024
- **`transformations.lag_structure`** — Retardos de I+D: 1, 2, 3 años; cloud: 1 año
- **`hypotheses`** — Fuentes, filtros y método de análisis por hipótesis

---

## Variables de entorno

| Variable | Obligatoria | Uso |
|----------|-------------|-----|
| `FMP_API_KEY` | Sí | Autenticación Financial Modeling Prep |
| `GITHUB_TOKEN` | No | Aumenta rate limit GitHub de 60 a 5000 req/h |

```powershell
$env:FMP_API_KEY = "tu_clave_fmp"
$env:GITHUB_TOKEN = "tu_token_github"
```

---

## Ejecución

```powershell
cd pipeline
python main.py
```

El script ejecuta la ingesta completa en orden H1 → H2 → H3 → H4 e imprime el progreso por hipótesis.
