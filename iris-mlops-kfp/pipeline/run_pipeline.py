import argparse

import kfp

from iris_pipeline import iris_pipeline

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="http://localhost:8080")
parser.add_argument("--experiment", default="iris-experiment")
parser.add_argument("--wait", action="store_true")
args = parser.parse_args()

client = kfp.Client(host=args.host)
print("Kubeflow Pipelines API:", args.host)

run = client.create_run_from_pipeline_func(
    iris_pipeline,
    arguments={},
    experiment_name=args.experiment,
    run_name="iris-prediction-run",
)
print("Run ID:", run.run_id)
print(f"Run in UI: {args.host}/#/runs/details/{run.run_id}")

if args.wait:
    result = run.wait_for_run_completion(timeout=1800)
    print("Final status:", result.run.status)
