# ai-platform

En lokal, produktionsliknande Kubernetes- och AI-plattform som körs på en Windows 11-laptop via WSL2 och Kind. Projektet är ett labb för att öva på att **drifta, säkra, övervaka och felsöka** AI-arbetsflöden, med en modulär uppbyggnad som går att bygga vidare på.

> **Status:** labbmiljö på en enda dator. Inte avsedd för skarp drift. Se [Begränsningar](#begränsningar).

## Arkitektur

```mermaid
flowchart TB
  user[Webbläsare / curl<br/>localhost] --> cp

  subgraph kind["Kind-kluster 'ai-platform' (Kubernetes 1.36, Calico)"]
    cp[control-plane<br/>portmappningar]
    w1[worker<br/>vanliga tjänster]
    w2[worker2 - GPU<br/>taint dedicated=gpu]
    cp --- w1
    cp --- w2

    w1 --> api[FastAPI<br/>ai-team-alpha]
    w1 --> s3[Silo, S3-lagring<br/>ml-storage]
    w1 --> mon[Prometheus + Grafana<br/>monitoring]
    w1 --> argo[Argo CD<br/>argocd]
    w2 --> ollama[Ollama<br/>ai-inference]
    w2 --> gpux[GPU-exporterare<br/>monitoring]
  end

  api --> ollama
  api --> s3
  gpux --> mon
  git[(GitHub)] --> argo
```

Lagren, uppifrån och ned: Windows 11, WSL2 (Ubuntu 24.04), Docker Engine, Kind (tre noder som Docker-containrar) och Kubernetes.

### Noder

| Nod | Roll |
|---|---|
| `ai-platform-control-plane` | Kontrollplan och portmappningar mot `localhost` |
| `ai-platform-worker` | CPU-nod för vanliga tjänster |
| `ai-platform-worker2` | GPU-nod (NVIDIA RTX), reserverad med taint `dedicated=gpu:NoSchedule` |

### Tjänster och portar

Alla portar är bundna till `127.0.0.1`.

| Tjänst | Namespace | Adress |
|---|---|---|
| Grafana | `monitoring` | http://localhost:30080 |
| Argo CD | `argocd` | https://localhost:30443 |
| FastAPI | `ai-team-alpha` | http://localhost:30800 |
| Silo (S3) API / konsol | `ml-storage` | http://localhost:30900 / http://localhost:30901 |
| Ollama | `ai-inference` | http://localhost:31434 |

## Vad som ingår

- **Nätverk och säkerhet:** Calico med Zero Trust-segmentering (Default Deny för Ingress och Egress, riktade undantag för DNS och för tjänster som behöver kommunicera). RBAC med isolerade namespaces, Roles och RoleBindings.
- **GPU:** NVIDIA Container Toolkit i GPU-noden och NVIDIA device plugin, så att poddar kan begära `nvidia.com/gpu`.
- **Lagring:** dynamiska volymer via Kinds `standard` StorageClass och S3-lagring med Silo (en underhållen MinIO-fork).
- **AI-flöde:** Kubernetes Job (Python/`boto3`) som hämtar data från S3 till en volym, ett FastAPI-API och Ollama med GPU-acceleration. API:et har även ett enkelt RAG-flöde (`/index` och `/ask`) över PDF-dokument.
- **Övervakning:** `kube-prometheus-stack` (Prometheus, Grafana, Alertmanager), egna dashboards för plattformen och GPU:n, en egen GPU-exporterare som läser `nvidia-smi`, samt larmregler.
- **GitOps:** Argo CD hanterar dashboards, teamets namespace, Ollama, API:et och extra övervakning från det här repot (`automated` med `selfHeal`, `prune: false`).

## Struktur

```text
.
├── kind-config.yaml          Klusterdefinition (noder, portar, GPU-montering)
├── bootstrap.sh              Kluster + Calico + GPU-taint
├── gpu-node.sh               NVIDIA Container Toolkit inne i GPU-noden
├── install.sh                Hela installationen, kan köras flera gånger
├── backup.sh / restore.sh    Säkerhetskopiera och återställa Silo-data
├── manifests/                Det som installeras utanför Argo CD (Silo, Helm values)
├── gitops/                   Det Argo CD hanterar (en mapp per app + app-*.yaml)
│   ├── api/  ollama/  team-alpha/  dashboards/  monitoring-extras/
├── jobs/                     Engångsjobb som körs för hand (datapipeline)
├── app/                      FastAPI-appen och Dockerfile
└── gpu-exporter/             GPU-exporteraren och Dockerfile
```

## Förutsättningar

- Windows 11 med WSL2 och Ubuntu 24.04
- NVIDIA-drivrutin installerad i **Windows** (`nvidia-smi` ska fungera i Ubuntu)
- Docker Engine i Ubuntu, NVIDIA Container Toolkit, `kind`, `kubectl`, `helm`, `openssl`
- Minst 12 GB RAM tilldelat WSL2 (`%USERPROFILE%\.wslconfig`):

  ```ini
  [wsl2]
  memory=12GB
  swap=8GB
  ```

- För Argo CD: en SSH-deploy-nyckel (`~/.ssh/argocd_deploy`) med läsåtkomst till repot

## Kom igång

```bash
git clone git@github.com:davidssonkalle3-code/ai-platform.git
cd ai-platform
bash install.sh 2>&1 | tee install.log
```

Skriptet bygger de lokala avbildningarna, skapar lösenord i klustret (aldrig i Git) och installerar allt. Lösenord hämtas därefter med `kubectl get secret`, se slutet av skriptets utskrift. Språkmodeller hämtas inte automatiskt:

```bash
kubectl exec -n ai-inference deploy/ollama -- ollama pull llama3.2:3b
```

### Exempel

```bash
curl -s localhost:30800/health
curl -s -G -X POST localhost:30800/generate \
  --data-urlencode "model=llama3.2:3b" \
  --data-urlencode "prompt=Förklara vad en Kubernetes-podd är."

# RAG: lägg en PDF i bucketen 'datasets', kör pipelinen, indexera och fråga
kubectl apply -f jobs/job-pipeline.yaml
curl -s -X POST localhost:30800/index
curl -s -G -X POST localhost:30800/ask --data-urlencode "question=..." --data-urlencode "k=6"
```

### Backup

```bash
bash backup.sh                      # sparar till ~/ai-platform-backup/<datum>/
bash restore.sh ~/ai-platform-backup/<datum>
```

## Designval och avvikelser

| Val | Skäl |
|---|---|
| Kubernetes 1.36 | Calicos manifest för 1.35 kräver en betafunktion som är avstängd som standard |
| NVIDIA device plugin i stället för GPU Operator | Operatorn är gjord för vanliga Linuxnoder, och stödet på WSL2 är begränsat |
| Egen GPU-exporterare i stället för DCGM | DCGM har begränsat stöd på WSL2 |
| Silo i stället för MinIO | MinIO-avbildningen gick inte längre att hämta, och den officiella utgåvan rapporteras vara arkiverad |
| Silo ligger utanför Argo CD | Den har data, och `prune` kan ta bort volymer |
| `prune: false` i alla Argo CD-appar | Ett fel i repot ska inte kunna radera tjänster automatiskt |
| Lokala avbildningar via `kind load` | Namespacet saknar internetåtkomst (Default Deny) och inget avbildningsregister används |

## Verifierat

- Klustret med tre noder, Calico, GPU i Kubernetes (testpodd och Ollama med `100% GPU`)
- RBAC (`kubectl auth can-i`) och nätverksreglerna (tillåten trafik går igenom, övrig trafik får time-out)
- Silo, Ollama, FastAPI, datapipelinen och RAG-flödet
- Prometheus, Grafana, GPU-exporteraren och Argo CD med fem appar

## Begränsningar

- **Allt körs på en laptop:** en control-plane, en GPU och en disk. Ingen redundans, och tjänsterna är borta när datorn är avstängd.
- **8 GB VRAM** sätter gränsen för modellstorlek. Små modeller (3B–7B) kan svara fel eller ytligt, särskilt på svenska.
- **Ingen inloggning** på API:et eller Ollama. Portarna är bara öppna mot den egna datorn.
- **Larm** syns bara i Grafana. Inga aviseringar skickas ännu.
- **RAG-flödet är en prototyp:** indexet ligger i minnet och på en fil, och kvaliteten har inte utvärderats.
- **`install.sh` är inte testad från noll** på en ny dator. `backup.sh` och `restore.sh` är inte testade mot ett återskapat kluster.
- Ollama-modeller, Prometheus-historik och Grafana-ändringar ingår inte i backupen.

## Lärdomar från bygget

- WSL2 behövde minst 12 GB RAM. Med mindre blev worker-noderna `NotReady` när övervakningen installerades.
- `fs.inotify.max_user_instances` måste höjas, annars startar inte device plugin.
- Argo CD-chartet tilldelar en HTTP-NodePort som standard (30080), vilket kolliderade med Grafana.
- Att installera Helm-chartet med `--wait` kan hänga utan tydligt fel. `kubectl get events` visade orsaken.
- Ollama kapar prompten tyst om den överskrider kontextfönstret, vilket påverkar RAG vid höga värden på `k`.

## Idéer framåt

- E-postaviseringar från Alertmanager
- Inloggning på API:et och egna användare i Grafana och Silo
- Flera team med egna namespaces som mall
- CI som kontrollerar manifesten
- Bättre RAG: flerspråkig embedding-modell, rensning av texten och utvärdering
- Flytta till en dedikerad maskin eller ett riktigt kluster
