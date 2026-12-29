#!/usr/bin/env bash
# Локальне розгортання Kubeflow Pipelines на кластері minikube.
#
# Використання:
#   ./scripts/kubeflow.sh up       - створити кластер "kubeflow" і встановити Kubeflow Pipelines
#   ./scripts/kubeflow.sh status   - поди, контейнери, деплої, репліки, сервіси, ресурси
#   ./scripts/kubeflow.sh ui       - відкрити доступ до Kubeflow Pipelines UI на http://localhost:8080
#   ./scripts/kubeflow.sh down     - видалити кластер "kubeflow"
set -euo pipefail

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

PROFILE="kubeflow"
K8S_VERSION="${K8S_VERSION:-v1.32.0}"
PIPELINE_VERSION="${PIPELINE_VERSION:-2.5.0}"
CPUS="${CPUS:-4}"
MEMORY="${MEMORY:-6144}"
NS="kubeflow"
KFP_REPO="github.com/kubeflow/pipelines/manifests/kustomize"

info() { echo -e "${YELLOW}$*${NC}"; }
ok()   { echo -e "${GREEN}$*${NC}"; }
fail() { echo -e "${RED}[ПОМИЛКА] $*${NC}" >&2; exit 1; }

check_tools() {
    info "[Перевірка] Docker, kubectl, minikube"
    for tool in docker kubectl minikube git; do
        command -v "$tool" &> /dev/null || fail "Не знайдено '$tool'"
    done
    docker info &> /dev/null || fail "Docker недоступний для користувача $(whoami)"
    if grep -qw docker <<< "$(id -nG)"; then
        ok "Користувач $(whoami) входить до групи docker"
    fi
}

tune_kernel() {
    info "[Ядро] Ліміти inotify для великої кількості подів"
    sudo sysctl fs.inotify.max_user_instances=2280
    sudo sysctl fs.inotify.max_user_watches=1255360
}

start_cluster() {
    info "[Кластер] minikube, профіль ${PROFILE}, Kubernetes ${K8S_VERSION}"
    if minikube status -p "$PROFILE" &> /dev/null; then
        ok "Кластер ${PROFILE} вже запущено"
    else
        minikube start -p "$PROFILE" --driver=docker \
            --cpus="$CPUS" --memory="$MEMORY" --kubernetes-version="$K8S_VERSION"
    fi
    kubectl config use-context "$PROFILE" > /dev/null
    minikube addons enable metrics-server -p "$PROFILE"
    minikube addons enable dashboard -p "$PROFILE"
}

install_kfp() {
    info "[Kubeflow] Kubeflow Pipelines ${PIPELINE_VERSION}"
    kubectl apply -k "${KFP_REPO}/cluster-scoped-resources?ref=${PIPELINE_VERSION}"
    kubectl wait --for condition=established --timeout=120s crd/applications.app.k8s.io
    # Повтор, якщо частина ресурсів ще не може бути створена (як у методичних вказівках)
    until kubectl apply -k "${KFP_REPO}/env/platform-agnostic?ref=${PIPELINE_VERSION}"; do
        echo "Повторна спроба застосувати ресурси"; sleep 20
    done
    # Образи з gcr.io/ml-pipeline більше недоступні (Google закрив Container Registry).
    # Ті самі версії MySQL та MinIO беремо з офіційних репозиторіїв Docker Hub.
    info "[Kubeflow] Заміна недоступних образів gcr.io/ml-pipeline на Docker Hub"
    kubectl -n "$NS" set image deployment/mysql mysql=mysql:8.0.26
    kubectl -n "$NS" set image deployment/minio minio=minio/minio:RELEASE.2019-08-14T20-37-41Z
    info "[Kubeflow] Очікування готовності всіх деплоїв (до 20 хв, перший раз завантажуються образи)"
    kubectl -n "$NS" wait --for=condition=available deployment --all --timeout=1200s
}

show_status() {
    info "=== Ноди ==="
    kubectl get nodes -o wide
    info "=== Усі поди кластера ==="
    kubectl get pods -A
    info "=== Запущені поди Kubeflow ==="
    kubectl -n "$NS" get pods --field-selector=status.phase=Running -o wide
    info "=== Запущені контейнери в подах Kubeflow ==="
    kubectl -n "$NS" get pods --field-selector=status.phase=Running \
        -o jsonpath='{range .items[*]}{.metadata.name}{":  "}{range .status.containerStatuses[*]}{.name}{"("}{.image}{") "}{end}{"\n"}{end}'
    info "=== Деплої, репліки, сервіси ==="
    kubectl -n "$NS" get deployments,replicasets,services
    info "=== Споживання ресурсів ==="
    kubectl -n "$NS" top pods 2> /dev/null || echo "metrics-server ще збирає дані, повторіть пізніше"
    kubectl top nodes 2> /dev/null || true
}

ACTION="${1:-up}"
case "$ACTION" in
    up)
        check_tools
        tune_kernel
        start_cluster
        install_kfp
        show_status
        ok "=== Kubeflow Pipelines готовий ==="
        echo "UI:        ./scripts/kubeflow.sh ui   (потім http://localhost:8080)"
        echo "Dashboard: minikube dashboard -p ${PROFILE} --url"
        ;;
    status) show_status ;;
    ui)
        info "Kubeflow Pipelines UI: http://localhost:8080 (Ctrl+C щоб зупинити)"
        kubectl -n "$NS" port-forward svc/ml-pipeline-ui 8080:80
        ;;
    down) minikube delete -p "$PROFILE" ;;
    *) echo "Використання: $0 {up|status|ui|down}"; exit 1 ;;
esac
