"""ML Ops pipeline для Kubeflow Pipelines (SDK kfp<2.0.0).

Кроки пайплайну:
  1. download-and-merge-csv - завантажує zip-архів з CSV (Iris з Kaggle), розпаковує і об'єднує в один CSV;
  2. train-model            - ділить дані на train/test, навчає модель і зберігає її разом з метриками;
  3. predict                - завантажує навчену модель і робить prediction для нових квітів.

Компіляція в YAML для завантаження через Kubeflow UI:
    python iris_pipeline.py            -> iris_pipeline.yaml
"""
from typing import NamedTuple

import kfp
from kfp import dsl
from kfp.components import InputPath, OutputPath, create_component_from_func

BASE_IMAGE = "python:3.10-slim"

KAGGLE_URL = "https://www.kaggle.com/api/v1/datasets/download/saurabh00007/iriscsv"
FALLBACK_URL = "https://raw.githubusercontent.com/mwaskom/seaborn-data/master/iris.csv"


# ---------------------------------------------------------------- 1. Дані
def download_and_merge_csv(url: str, fallback_url: str, output_csv: OutputPath("CSV")):
    """Завантажує zip з CSV-файлами, розпаковує їх і об'єднує в один файл.

    Основа - функція download_and_merge_csv з методичних вказівок.
    Якщо основне джерело недоступне, використовується резервний CSV з GitHub.
    """
    import glob
    import os
    import urllib.request
    import zipfile

    import pandas as pd

    extract_dir = "data"
    os.makedirs(extract_dir, exist_ok=True)
    try:
        # Download the zip
        zip_path = "dataset.zip"
        print(f"Downloading dataset from {url}")
        urllib.request.urlretrieve(url, zip_path)
        # Extract CSVs
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(extract_dir)
            print("Extracted files:", z.namelist())
    except Exception as err:  # noqa: BLE001
        print(f"Primary source failed ({err}). Using fallback: {fallback_url}")
        urllib.request.urlretrieve(fallback_url, os.path.join(extract_dir, "iris.csv"))

    # Merge
    csv_files = glob.glob(f"{extract_dir}/*.csv")
    print("CSV files to merge:", csv_files)
    df = pd.concat([pd.read_csv(csv_file) for csv_file in csv_files])
    df.to_csv(output_csv, index=False)
    print(f"Merged dataset: {df.shape[0]} rows, {df.shape[1]} columns")
    print(df.head())


# ---------------------------------------------------------------- 2. Навчання
def train_model(
    data: InputPath("CSV"),
    test_size: float,
    model: OutputPath("Model"),
    mlpipeline_metrics: OutputPath("Metrics"),
) -> NamedTuple("TrainOutputs", [("accuracy", float)]):
    """Готує дані, навчає RandomForest і оцінює модель на тестовій вибірці."""
    import json
    from collections import namedtuple

    import joblib
    import pandas as pd
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, classification_report
    from sklearn.model_selection import train_test_split

    df = pd.read_csv(data)
    # Службовий стовпець Id (є в Kaggle-версії) не є ознакою
    df = df.drop(columns=[c for c in df.columns if c.lower() == "id"])
    target = df.columns[-1]
    features = list(df.columns[:-1])
    X, y = df[features], df[target]
    print(f"Features: {features}; target: {target}")
    print("Classes:", sorted(y.unique()))

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=42, stratify=y
    )
    clf = RandomForestClassifier(n_estimators=100, random_state=42)
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    accuracy = float(accuracy_score(y_test, y_pred))
    print(f"Train size: {len(X_train)}, test size: {len(X_test)}")
    print(f"Accuracy: {accuracy:.4f}")
    print(classification_report(y_test, y_pred))

    joblib.dump({"model": clf, "features": features}, model)

    # Метрики, які Kubeflow показує на вкладці Run output
    with open(mlpipeline_metrics, "w") as f:
        json.dump({"metrics": [
            {"name": "accuracy-score", "numberValue": accuracy, "format": "PERCENTAGE"},
        ]}, f)

    return namedtuple("TrainOutputs", ["accuracy"])(accuracy)


# ---------------------------------------------------------------- 3. Prediction
def predict(model: InputPath("Model"), samples_json: str, predictions: OutputPath("CSV")):
    """Робить prediction навченою моделлю для нових вимірів квітів."""
    import json

    import joblib
    import pandas as pd

    bundle = joblib.load(model)
    clf, features = bundle["model"], bundle["features"]

    samples = pd.DataFrame(json.loads(samples_json), columns=features)
    samples["prediction"] = clf.predict(samples[features])
    proba = clf.predict_proba(samples[features]).max(axis=1)
    samples["confidence"] = proba.round(3)

    print("Prediction results:")
    print(samples.to_string(index=False))
    samples.to_csv(predictions, index=False)


# ---------------------------------------------------------------- компоненти
download_op = create_component_from_func(
    download_and_merge_csv, base_image=BASE_IMAGE, packages_to_install=["pandas==2.2.2"]
)
train_op = create_component_from_func(
    train_model, base_image=BASE_IMAGE,
    packages_to_install=["pandas==2.2.2", "scikit-learn==1.5.1", "joblib==1.4.2"],
)
predict_op = create_component_from_func(
    predict, base_image=BASE_IMAGE,
    packages_to_install=["pandas==2.2.2", "scikit-learn==1.5.1", "joblib==1.4.2"],
)

DEFAULT_SAMPLES = "[[5.1, 3.5, 1.4, 0.2], [6.2, 2.9, 4.3, 1.3], [7.7, 3.0, 6.1, 2.3]]"


@dsl.pipeline(
    name="iris-prediction-pipeline",
    description="Завантаження даних Iris, навчання RandomForest та prediction виду квітки",
)
def iris_pipeline(
    url: str = KAGGLE_URL,
    fallback_url: str = FALLBACK_URL,
    test_size: float = 0.2,
    samples_json: str = DEFAULT_SAMPLES,
):
    download_task = download_op(url=url, fallback_url=fallback_url)
    download_task.set_display_name("1. Download and merge CSV")

    train_task = train_op(data=download_task.outputs["output_csv"], test_size=test_size)
    train_task.set_display_name("2. Train model")

    predict_task = predict_op(model=train_task.outputs["model"], samples_json=samples_json)
    predict_task.set_display_name("3. Predict")

    # Кеш вимкнено, щоб кожен запуск реально виконував усі кроки
    for task in (download_task, train_task, predict_task):
        task.execution_options.caching_strategy.max_cache_staleness = "P0D"


if __name__ == "__main__":
    kfp.compiler.Compiler().compile(iris_pipeline, "iris_pipeline.yaml")
    print("Compiled: iris_pipeline.yaml")
