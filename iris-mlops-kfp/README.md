# Iris MLOps pipeline у Kubeflow Pipelines (практичний проєкт №3)

ML Ops pipeline для prediction виду квітки ірису, розгорнутий у локальному Kubeflow Pipelines на кластері minikube.

## Кроки пайплайну

1. **Download and merge CSV** - завантажує zip-архів Iris з Kaggle, розпаковує CSV і об'єднує їх (резервне джерело - GitHub).
2. **Train model** - ділить дані на train/test (80/20), навчає RandomForest, рахує accuracy.
3. **Predict** - завантажує модель і визначає вид квітки для нових вимірів.

## Структура

| Файл | Призначення |
|---|---|
| `scripts/kubeflow.sh` | кластер minikube + Kubeflow Pipelines 2.5.0: `up`, `status`, `ui`, `down` |
| `pipeline/iris_pipeline.py` | компоненти та пайплайн (SDK `kfp<2.0.0`) |
| `pipeline/iris_pipeline.yaml` | скомпільований пайплайн для завантаження через UI |
| `pipeline/run_pipeline.py` | запуск пайплайну через Kubeflow Pipelines API |
| `requirements.txt` | SDK `kfp<2.0.0` |

## Запуск

```bash
./scripts/kubeflow.sh up                 # кластер і Kubeflow Pipelines
./scripts/kubeflow.sh ui                 # UI на http://localhost:8080 (окремий термінал)
python3 -m venv .venv-kfp && . .venv-kfp/bin/activate
pip install -r requirements.txt
cd pipeline
python iris_pipeline.py                  # компіляція в iris_pipeline.yaml
python run_pipeline.py --wait            # запуск у Kubeflow
```
