# 운영과 개발

Pages Source는 **GitHub Actions**로 설정합니다. Actions의 contents/pages write 및 OIDC가 허용되어야 합니다.

```sh
gh workflow run fidelity.yml -R postmelee/rhwp-fidelity-dashboard -f ref=v0.9.0
gh workflow run fidelity.yml -R postmelee/rhwp-fidelity-dashboard -f ref=67b4ff8d3a55e5bb50c46a44315de749a4ef07a7
gh workflow run pages.yml -R postmelee/rhwp-fidelity-dashboard
gh run list -R postmelee/rhwp-fidelity-dashboard
```

ref를 비우면 stable backlog를 처리합니다. 실패한 같은 계약을 3회 제한 이후에도 다시 측정하려면 ref를 지정합니다. 수동 실행은 항상 허용되며 보존된 시도 수에는 포함됩니다. 제한은 data branch에 보존된 측정 시도를 기준으로 하므로 ledger 기록 자체가 실패한 인프라 장애는 Actions에서 별도로 확인해야 합니다. 재배포만 필요하면 **Pages → Run workflow**를 실행합니다. Pages는 원장만 읽고 HTML과 JSON을 게시한 뒤 실제 공개 파일을 대조합니다. schedule 자체가 GitHub에서 비활성화되거나 resolver가 네트워크 오류로 실패하면 해당 Actions 상태를 확인해야 합니다.

이 저장소를 clone한 뒤 저장소 루트에서 Python 3.12 이상으로 실행합니다. 아래 로컬 명령은 빈 ledger의 페이지를 검증하며 upstream 엔진을 빌드하지 않습니다:

```sh
python3 -m unittest discover -s tests -v
python3 scripts/pipeline.py build --ledger empty-ledger --out site
python3 -m http.server 8000 --directory site
# 다른 터미널
python3 scripts/http_smoke.py
```

Checks workflow가 단위 테스트, actionlint, 페이지 build와 HTTP smoke를 수행합니다. 단위 테스트의 숫자는 실제 렌더 점수가 아닙니다.


## 빌드 시간과 장애 확인

Native release와 fresh WASM release의 cold build가 대부분의 시간을 차지합니다. 실제 첫 정상 실행에서는 각각 약 24분과 18분이었습니다. 개별 producer 명령은 60분, 측정 job은 180분으로 제한합니다. PDF raster preflight가 먼저 실행되며 단계별 시간을 로그에 남깁니다. workflow의 녹색 상태만으로 실측 성공을 판단하지 말고 immutable JSON의 backend/document 상태를 확인하세요.

[검증 이력](VERIFICATION.md) · [자동화 설계와 재시도 정책](ARCHITECTURE.md) · [문서 목록](README.md)

## Upstream PR 증적 재현

[대시보드 이슈 #1](https://github.com/postmelee/rhwp-fidelity-dashboard/issues/1)과 [upstream 이슈 #9242](https://github.com/edwardkim/rhwp/issues/9242)의 첫 수집 범위는 [Render Diff run 44925877031 attempt 1](https://github.com/edwardkim/rhwp/actions/runs/44925877031/attempts/1)의 artifact 14716643303입니다. 저장한 ZIP과 원본 증적 commit이 있는 upstream checkout으로 숫자 원장을 재현할 수 있습니다. 두 명령은 JSON을 표준출력에 씁니다.

```sh
python3 scripts/pr_evidence.py "$ARTIFACT_ZIP" | cmp - corpus/pr-evidence/render-diff-44925877031-1.json
python3 scripts/check_pr_9024.py --upstream "$UPSTREAM_CHECKOUT" | cmp - corpus/pr-evidence/visual-sweep-9024.json
```

Render Diff는 ZIP 해시 검증 후 Canvas·PDF 결과 JSON과 빌드·브라우저 소비 영수증을 읽습니다. CI에서 확인한 1쪽 범위와 이미지 크기 결과를 표시합니다. 문서 전체 쪽수, base 측정 및 독립 한컴 Print는 해당 artifact에서 미확인입니다. WASM 패키지의 해시와 브라우저에서 수신한 WASM 해시를 대조할 수 있으며 PDF용 Native CLI의 실행 경로는 workflow에 기록되어 있습니다. Native CLI 바이트 해시는 공개 영수증에서 미확인입니다.

별도 [PR #9024의 Visual Sweep](https://github.com/edwardkim/rhwp/pull/9024)은 같은 HWPX와 독립 한컴 Print PDF를 사용한 Native 및 WASM의 base/head 결과입니다. 비교 TSV의 raw 수치를 해시가 확인된 두 쪽 원본 TSV의 표시 정밀도와 대조합니다. 동일 backend·입력·참조·DPI·compat·래스터 및 글꼴 조건의 공통 쪽에서만 차이를 표시합니다. 두 검증 harness의 스크립트 변경은 결과 이미지의 범례 글꼴 선택에 국한됩니다.

## Print 영수증 묶음의 릴리즈 측정

`corpus/receipt-cohort.json`은 엔진 커밋, 원본 인벤토리 커밋, 영수증 SHA-256과 각 원본·PDF의 바이트 및 쪽수를 고정합니다. upstream은 이 묶음을 공개 검증 입력 34종·46쪽으로 설명합니다. [검증 입력의 용도](https://github.com/edwardkim/rhwp/blob/2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0/mydocs/pr/assets/hyunmyungjanelee_20261112/README.md)

Actions의 **Receipt-backed release measurement**를 main에서 수동 실행할 수 있습니다. 첫 문서 2쪽의 양쪽 측정이 성공하면 동일 runner에서 나머지 33문서를 측정합니다. 두 단계의 실제 실행물과 환경 해시는 각 단계에 기록합니다. 실패한 job을 재실행하면 새 attempt가 생깁니다. 한 attempt의 빈 쪽을 다른 attempt의 점수로 채우지 않습니다. 숫자 artifact는 14일간 보존되고, main의 수동 실행은 완료 후 **Archive release cohort**가 data 브랜치의 `cohorts/<run>-<attempt>.json`에 보존합니다. PR 실행은 생산 head와 테스트한 merge SHA를 대조한 명시적 `corpus/receipt-import.json`으로 반영합니다.

사이트의 문서·페이지 탭에서 해당 실행의 양쪽 결과, 쪽수 일치, 분포와 낮은 점수를 확인합니다. 전체 경로 원장에는 원본 대신 경로의 UTF-8 SHA-256, Git blob, 루트, 형식, 검사별 이관과 실측 상태를 게시합니다. 저장소 상대 경로를 입력하면 브라우저 안에서 같은 해시를 계산합니다. 지정 영수증 집합 밖의 행은 다른 정답 PDF가 존재할 수 있습니다. 원본·PDF·PNG·개별 글꼴은 게시하지 않습니다.


### 로컬 Hancom Print 영수증으로 추가 경로 측정

측정 전 원본 트리는 인벤토리 커밋 `2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0`에 고정한다. 로컬에서 생성한 PDF를 동일 checkout의 영수증 상대 경로에 두고, upstream `audit_print_pairs.py`가 지원하는 `cases[]` Print 기록을 사용한다. 기존 묶음 JSON 또는 upstream 갱신 도구가 `--receipt-dir`에 쌓은 job별 JSON 디렉터리를 지정할 수 있다. 원본과 PDF 경로가 같은 영수증의 내용이 충돌하면 해당 원본에 `conflicting_receipts`를 남겨 검토할 수 있다. 실행물은 별도 엔진 checkout에서 빌드한다. Linux 측정 도구 설치 버전은 `.github/workflows/receipt-shards.yml`에 있다.

```sh
git -C "$inventory_checkout" fetch --filter=blob:none --no-tags --depth=1 origin 77e4c3d1369623818e8cf3213e3fdc21d8e6502e
prepared=$(python3 scripts/local_print_intake.py "$inventory_checkout" "$receipts" "$private_dir/intake" \
  --metadata-evidence "$numeric_metadata_approval" --compat 2022)
python3 scripts/cohort_shards.py "$engine_checkout" "$private_dir/results" \
  --local-corpus "$prepared" --engine-sha "$engine_sha" --pages-per-shard 32
```

감사기는 [rhwp #9410](https://github.com/edwardkim/rhwp/pull/9410)의 고정 커밋에서 읽는다. 위 명령은 rhwp 저장소를 가리키는 origin에서 감사기 Git 객체를 받아 오며, 원본 checkout은 인벤토리 커밋에 유지한다. 한컴 2024 일반 인쇄는 상태·다운로드·실제 파일의 근거가 일치할 때 수용한다. 준비한 manifest의 PDF 출처에 제품 빌드와 출력 모드를 기록한다(영수증에 제공된 필드 기준).

`intake.json`은 전체 경로에 영수증 상태를 남긴다. 원본 목록과 감사기의 Git SHA는 각각 `corpus_sha`와 `receipt_auditor_sha`에서 확인한다. 원본 Git blob과 현재 바이트가 다르거나 유효한 PDF가 복수인 경로는 선택을 보류한다. 준비한 폴더에는 원본과 PDF가 들어 있으므로 로컬에 보관한다. 같은 실행을 다시 시작하면 쪽 범위·실행물·환경이 일치하는 완료 샤드를 재사용한다. `plan.json`, `status.json`, `shard-*.json`에서 해당 엔진의 실행 범위와 수치를 검토할 수 있다. 이 명령은 결과를 공개 원장에 전송하지 않는다.


### 추적 코호트의 샤드 실행과 재개 점검

Actions의 **Verify receipt shards**에서 정확한 engine SHA와 `scope=tracked`를 선택하면 현재 추적 코호트의 Print 영수증과 등록 근거를 검증하고 모든 문서를 샤드로 실행합니다. 기본 `original`은 기존 Print 영수증 묶음을 사용합니다. 완료 검사기는 선택한 입력 명세에서 문서·backend·쪽 키를 계산하고 샤드 출력이 각 키를 정확히 한 번씩 포함하는지 확인합니다. 예정대로 첫 샤드를 재사용했는지와 같은 생산물·환경으로 실행했는지도 함께 확인합니다. 결과는 수치 artifact로 보관합니다.

### 과거 안정 릴리즈의 생산기 호환성

Stable Track은 측정 job을 시작하기 전에 태그를 Git 커밋으로 해석하고 현재 Visual Sweep 생산기에 필요한 스크립트와 옵션을 검사합니다. 확인된 누락은 `compatibility/<run>-<attempt>.json`에 기록하고 다음 릴리즈를 확인합니다. 정적 검사를 통과한 릴리즈는 실제 빌드 및 측정으로 진행합니다. 인증·권한, 요청 제한, 시간 초과, API 응답 오류는 이후 시도에서 재확인합니다.

Run history의 **Stable release compatibility**에서 고정된 커밋과 판정 근거를 확인할 수 있습니다. 기존 측정 및 실패 기록은 `cohorts/`에서 계속 조회할 수 있습니다. 스크립트나 옵션 요구가 달라지면 생산기 계약 식별값도 바뀌어 이전 판정은 새 계약에 적용되지 않습니다.


### 새 원본 인벤토리 고정

`python3 scripts/corpus_inventory.py UPSTREAM --source-snapshot COMMIT_SHA --rows FILE`은 선택한 upstream 커밋의 HWP/HWPX 경로·Git blob·파일 모드를 출력한다. 같은 내용의 여러 경로는 각각 남긴다. 이 원장은 새 원본을 수집할 인벤토리의 분모를 고정하는 데 사용하며, 각 PDF 영수증과 실측을 이어서 검증한다. `--check`는 기존 공개 기준 인벤토리를 검증한다.

### Upstream 색인으로 Print 대상 자동 수집

정기 stable 및 devel 계획 작업은 upstream devel의 정확한 커밋에서 `tools/oracle_public/print_receipt_index.json`과 그 색인이 고정한 영수증 바이트를 읽습니다. 원본 경로는 현재 고정 인벤토리의 일반 Git 파일이어야 합니다. 공식 Windows 한컴 Print 작업의 원본 그대로·method 0·one-up 계약과 원본 및 PDF 해시, PDF 바이트 수와 쪽수를 대조합니다. HWP의 OLE 요약 정보 및 HWPX의 `version.xml`에 기록된 저장 제품은 원본 식별과 수집 검증에 씁니다. 실측 실행 시에는 정답 PDF의 인쇄 제품에서 조판 세대를 선택합니다. 원장에는 2010·2018·2020·2022 저장 버전을 2022, 2024 저장 버전을 2024로 기록합니다. 저장 메타데이터 부족, 수동 Print, 전처리, 충돌 및 확인되지 않은 조건을 포함하는 사례는 자동 수집을 보류합니다.

현재 한컴 2020·2024 PDF 드라이버의 `cases-v1` 기록은 요청에 전처리 옵션을 사용하지 않았고 성공 상태와 다운로드가 같은 작업·엔진·인쇄 방식·쪽수·원본 무가공 표식을 보고할 때 수용합니다. 내려받은 PDF의 크기·해시·쪽수도 대조합니다. 한컴 2020은 기존 출력 모드 이름을 그대로 쓰므로, 예전 `preprocess: null` 기록과 현재의 `input_preprocess: "none"` 기록을 구분합니다. 현재 형식에서 요청이나 다운로드 기록이 빠지면 수집을 보류합니다.

계획과 측정, 보관 작업은 같은 해시의 입력 스냅샷을 사용합니다. 새로 채택한 원본과 근거는 `data` 브랜치의 `receipt-intake/<sha256>.json`에 영구 기록되고 새 실측 원장이 해당 해시를 참조합니다. upstream 색인을 읽을 수 없으면 이미 보관한 스냅샷으로 실행합니다. 개별 Print 작업 및 공개 미리보기의 허용 범위는 별도로 관리합니다. 저장되는 자동 스냅샷에는 수치 측정용 경로와 근거만 들어 있습니다.

매일 01:11 UTC에는 같은 워크플로의 `intake` 경로가 upstream 색인을 독립적으로 확인합니다. 수동 실행에서도 `track=intake`를 선택할 수 있습니다. 변경이 있으면 검증된 영수증 스냅샷만 영구 보관하고, 같으면 업로드 전에 종료합니다. upstream 조회 장애는 이 실행의 실패로 기록합니다. 이후 릴리즈·devel 측정이 이 원장을 읽으며, 양쪽 렌더러의 쪽별 결과가 있어야 실측 범위에 반영됩니다.

계획 산출물은 생성한 artifact ID로 내려받으며, 측정 작업만 다시 실행해도 계획에 고정된 같은 입력 스냅샷을 사용합니다. 보관 작업만 재실행해 측정 숫자 artifact가 새 attempt에 없으면 전체 워크플로를 다시 시작합니다.

### 기존 PDF의 위치 확인

resolver가 이름으로 PDF 후보를 찾은 원본에도 기존 원장을 대조합니다. 원본 경로와 해시가 맞는
Print 작업은 `review_print_table`, 두 파일의 경로와 해시가 맞는 기록은 `review_paired_files`에서
먼저 검토합니다. 바이트만 같은 다른 경로에 Print 작업이 기록된 경우에는 이름 후보도 계속 검토합니다.
upstream 시각 검증 원장에 정확한 원본 경로와 보존된 PDF의 SHA-256이 있으면 작업 행의 `visual_ledger_leads`에 PDF와 근거 표를 남깁니다. 새 인쇄를 검토하던 경로는 기존 PDF 검토 대상으로 옮깁니다. 당시 인쇄한 원본의 해시와 출력 조건은 별도로 확인해야 합니다.
각 경로에는 기존 PDF 후보와 감사 상태, 고정 인벤토리의 `oracle_state`가 있습니다. 원본 원장에 `visual_deferrals`가 있으면 해당 검사 축과 추적 이슈를 함께 제공합니다. 예를 들어 `ready` 경로에도 upstream의 `oracle` 축 이관 이력이 있을 수 있습니다. 실제 측정 편입에는 개별 Print 조건 검증이 필요합니다.

`Verify oracle queue`의 `registered-print.json`에서
`acquisition.queue.review_pdf_name_leads`를 열면 원본 경로·SHA-256과
`pdf_review_leads`의 PDF 경로를 함께 볼 수 있다. 이 목록은 고정 corpus에서
기존 resolver가 짝을 찾지 못했거나 수집하지 않는 원본을 대상으로 파일명과
형식 규칙을 적용한 결과다. 동명 문서, 다른 한컴 버전, 일부 쪽만 출력한 PDF도
들어갈 수 있다. 해당 원본과 PDF의 실제 해시·전체 쪽수 및 독립 Print 기록을
확인한 뒤 영수증 수집 절차를 적용한다. 이름만 일치하는 경로는 미측정으로 집계한다.


같은 바이트의 원본을 조사할 때는 `registered-print.json`의 `alias_review`에서 각 후보의
`same_basename`을 확인합니다. `different_basename`은 Print 영수증의 입력과 파일명이 다른 경우입니다.
이 경로는 현재 별칭 등록 조건을 충족하지 않으므로 해당 이름으로 인쇄된 근거를 찾습니다.
`conflicting_recipes`와 `existing_pdf_review`에서는 출력 조건과 다른 PDF 후보도 확인합니다.

### 기존 기준 PDF 후보 일괄 대조

`Verify oracle queue`의 `candidate-print-review.json`은 고정 인벤토리에서 기존 PDF를 검토 중인 경로를 한 번씩 기록한다. Git tree의 일반 PDF blob을 확인해 SHA-256과 실제 쪽수를 읽고, 이미 확보한 파일 해시·쪽수·Print 작업 기록을 연결한다. 같은 PDF blob을 여러 경로에서 참조하면 한 번만 읽는다. 후보마다 실제 값과 기록의 일치 여부를 보존한다.

`review_print_job`은 해당 원본과 기준 PDF를 연결할 작업 기록이 있어 영수증 확인을 우선할 수 있다는 뜻이다. `verified_pair_needs_intake`는 기존 resolver 감사의 검증 쌍에 대한 편입이 남았다는 뜻이다. 충돌·원본 별칭·이름만 맞는 후보·읽을 수 없는 PDF도 사유를 남긴다. 측정은 기존 영수증 검증과 편입 절차를 통과한 쌍에서 이어진다.

### 한컴 인쇄 전 원본 확인

같은 `oracle-queue` 아티팩트의 `print-source-plan.json`에서 기존 근거 검토를 거쳐
`check_local_print_preflight`로 분류된 경로를 확인할 수 있습니다. 목록의 `registered_print_sha256`은 함께 사용한 원장의 파일 해시입니다. 고정 원본 커밋에서
경로와 Git blob을 찾고 실제 바이트의 SHA-256을 재검증합니다. 같은 바이트를 가진
경로들은 한 묶음에 보존하며, 작은 파일부터 정렬합니다. 각 경로의 `saved_layout`은
원본의 저장 버전에서 읽은 레이아웃 호환값입니다. 판독할 수 없는 값은 `null`입니다.
저장 호환 모드를 판정할 수 없는 각 경로의 `layout_review`에는 기존 HWP3, 확장자와
컨테이너 서명의 차이, 저장 버전 부재·판독 실패 또는 매핑되지 않은 제품 버전이 표시됩니다.
`layout_review_counts`는 사유별 경로 수입니다. 이 경로는 원래 이름과 해시로 계속
집계하며, 별도의 근거로 호환 모드를 확인한 뒤 인쇄 환경을 선택합니다.

`Verify oracle queue`는 선택한 upstream 커밋의 영수증 색인도 Track과 같은 조건으로
검사합니다. 수동 실행에서 `reference_sha`에 검토할 PR의 40자리 커밋 SHA를 지정하면
그 시점의 원본·PDF·쪽수와 인쇄 근거를 대조할 수 있습니다. `registered-print.json`의
`indexed_candidates`에는 후보의 원본 경로, 두 파일의 해시, PDF 쪽수, 영수증 출처가
있습니다. 아직 Track에 들어가지 않은 검증 쌍은 `indexed_pending_intake`에 남고,
같은 바이트의 다른 경로는 별칭 검토 대상으로 남습니다. 이 경로들은 신규 인쇄 목록에서
제외됩니다. 실행 이력과 공개 실측률은 기존 Track 수집 및 렌더링 절차가 갱신합니다.

로컬 인쇄를 준비할 때 최신 원장의 새 정답지를 먼저 확인하고, 선택한 경로의 원본과
작업 환경에서 지원하는 인쇄 프로필을 확인합니다. 같은 바이트여도 파일명이나 연결
리소스에 따라 실제 출력이 달라질 수 있으므로 경로별 판정을 보존합니다. 인쇄가 끝난
원본·PDF와 영수증은 기존 수집 절차로 검증합니다. 이 목록의 작성은 원본 점검이며,
실측 커버리지는 해당 릴리즈에서 두 렌더러의 쪽별 측정이 완료된 뒤 증가합니다.

### 실행 중 보관하는 Track 체크포인트

Track은 두 백엔드의 pilot이 끝나면 숫자 결과를 즉시 업로드합니다. 이어서 expanded 범위에서 문서당 최대 4쪽인 앞쪽 4개를 고정 순서로 먼저 측정합니다. 두 백엔드가 기준 PDF와 같은 쪽수를 모두 계산하면 이 묶음을 14일 보관하는 수치 전용 **expanded checkpoint**로 올립니다. 나머지 측정은 같은 job에서 이어집니다. 같은 runner의 원본·PDF·글꼴, 실행물, 런타임과 출력 기록이 다시 일치할 때 해당 문서의 결과를 이어받습니다.

후속 측정이 끊기면 archive job은 같은 원래 run·attempt에서 업로드가 끝난 아티팩트를 확인해 보관합니다. 복구한 expanded 결과는 양쪽에서 관측한 문서만 포함한 **부분 측정**으로 기록합니다. job 전체가 멈춘 경우 GitHub가 중단 전에 수신한 아티팩트까지 남습니다. 이후 시도는 별도 작업 환경에서 측정하며, 남은 대형 문서는 전수 측정 단계의 일부입니다.

### 서로 다른 runner에서 Track 측정하기

`Track receipt cohort`의 수동 입력 `distributed=true`는 pilot과 expanded를 모두 새로 측정하는
계획에서 샤드별 Linux worker를 선택합니다. 같은 방식을 주기 실행에 적용하려면 저장소 변수
`TRACK_PARALLEL_WORKERS=true`를 설정합니다. 계획이 256개 샤드를 초과하거나 해당 upstream
커밋의 배포 고지 도구를 확인할 수 없으면 기존 단일 runner에서 측정합니다.

동일한 Ubuntu 이미지에서도 호스팅 공급자에 따라 Linux 커널이 다를 수 있습니다. 원장은
pilot의 worker 환경을 기준으로 삼으며 pilot 결과가 없으면 계획에서 결과가 있는 첫 샤드의
환경을 사용합니다. 다른 전체 환경 해시를 가진 worker의 원본 수치·실행·업로드 근거는
`shard_execution.other_environments`에 보존합니다. 이 경우 해당 문서는 기본 환경 점수에서
미측정으로 남고 비교 상세에 다른 환경의 실행이 표시됩니다. 같은 자료·엔진으로 다음
측정이 선택되면 단일 runner로 다시 실행합니다.

빌드 job이 고정 SHA에서 두 실행물을 만들고 pilot을 측정합니다. worker들은 같은 빌드의
해시를 검증한 후 계획에 지정된 원본·Print PDF·글꼴로 측정합니다. 최대 세 worker가 동시에
실행됩니다. 빌드와 샤드 입력, 완료된 worker의 숫자 산출물을 보존하는 7일 동안 Actions의
**Re-run failed jobs**로 실패한 worker를 다시 시도할 수 있습니다. 각 worker는 원래 계획의 입력 명세와 빌드 영수증을 대조합니다.
다른 입력이나 실행물에서 가져온 결과는 거부합니다.

숫자 원장 판본 4의 `shard_execution.stages`에는 예정된 샤드별 실제 측정 attempt, 생산 job·artifact ID 및 업로드 ZIP 해시, 런타임
해시, 입력 manifest 및 숫자 원문의 해시가 있습니다. 수치가 도착하지 않은 샤드는
`missing_numeric_artifact`로 남고 해당 쪽의 충실도는 미측정입니다. 중간까지 측정한 worker도 실제로 관측한 문서·쪽만 보관합니다. 재시도 원장은 해당 worker의 최신 시도를 가리키며 이전 공개 원장도 보존됩니다. 각 worker의 수치는
기존 쪽 표와 샤드 색인에서 읽을 수 있습니다. 공개 기록은 Track의 기존 보관·게시 job이
담당합니다.

실행 상세에는 각 worker에서 두 렌더러의 쪽수가 기준 PDF와 일치한 문서·쪽을 세어 전체 환경에서 실측한 범위도 표시합니다. 점수 분포와 쪽별 비교 표에는 기본 환경에서 실측한 값이 들어갑니다.

### Track 숫자 원장의 샤드 검증과 추출

공개 Track 실행의 **Verified numeric shard index**는 페이지 예산에 따라 기록의 문서 범위를 일정하게 나누고, 실제 stage의 run·attempt·생산 커밋, 빌드·환경 해시, 문서별 아티팩트 검증에 사용할 체크포인트 SHA-256을 제공합니다. 양쪽의 모든 기준 쪽을 측정했고 쪽수가 같은 샤드만 완료로 분류합니다. 쪽수 차이, 실패, 남은 입력은 실행 기록에 남습니다.

공개 숫자 원장과 색인으로 완료 샤드 하나를 수치 전용 JSON으로 복원할 수 있습니다.

```sh
python3 scripts/cohort_checkpoint_index.py 45080236986-1.json checkpoint.json \
  --index 45080236986-1-checkpoints.json --stage expanded --shard 0
```

색인과 원장이 일치하는 경우에만 점수와 manifest·TSV 해시를 복원합니다. 체크포인트는 이미 원장에 기록된 시도의 수치 증거로 사용합니다. 진행 중인 렌더링 작업이나 다른 실행의 점수를 합치는 정책은 변경하지 않습니다.


자동 수집 범위를 수동 샤드로 검증할 때에는 실행 기록의 `intake_sha256`에 맞는 `receipt-intake/<sha256>.json`을 가져옵니다. 샤드 실행과 최종 검증에 숫자 원장과 스냅샷을 함께 넘깁니다. 원장에 기록된 스냅샷 다이제스트, 엔진 SHA, 전체 코호트 범위가 실제 입력과 일치해야 진행합니다.

```sh
python3 scripts/cohort_shards.py "$engine_checkout" "$work" --engine-sha "$engine_sha" \
  --scope tracked --receipt-intake "$snapshot" --receipt-record "$record" --pages-per-shard 128
python3 scripts/check_shard_replay.py --work-dir "$work" --engine-sha "$engine_sha" \
  --scope tracked --receipt-intake "$snapshot" --receipt-record "$record" --pages-per-shard 128 --expected-reused 0
```

`acquisition.queue.review_print_table`에는 보존된 `references.tsv`의 원본 SHA-256과
인벤토리 바이트가 같고 실제 PDF의 크기·SHA-256까지 일치하는 검토 대상이 있습니다.
`print_table_leads`의 작업 ID와 원본 경로, `exact_path`, PDF, 기록된 쪽수를 함께 확인합니다.
같은 바이트의 파일도 경로·파일명에 따라 인쇄 결과가 달라질 수 있습니다. 측정에 편입할 때는
원본별 인쇄 조건과 실제 PDF 쪽수를 별도로 검증합니다.

PR 증적 JSON에서 원본과 PDF의 경로·해시, 같은 행의 작업 ID, 한컴 빌드와 전처리 없는
one-up Print 기록이 연결되면 같은 검토 대기열에 표시합니다. 저장소 상대 경로나 증적
파일 기준 상대 경로로 입력을 하나로 식별하고, 고정 tree에 있는 실제 PDF의 SHA-256을
대조합니다. 이때 `table`은 JSON 경로이고 `evidence_sha256`은 그 파일의 해시입니다.
쪽수가 기록된 경우에만 `recorded_pages`를 제공합니다. 실측 집계는 릴리즈 실행이 완료된 뒤 갱신합니다.

파일명이 다른 HWPX도 같은 원본 바이트와 같은 Print 조건을 확인한 경우에는 기존 PDF를 재사용할 수 있습니다.
`self-contained-hwpx-v1`은 고정 인벤토리에서 두 입력의 실제 SHA-256과 바이트를 대조하고,
패키지 외부 자원, 경로를 표시하는 필드와 동적 요소가 없는 범위만 확인합니다. 각 경로는 실제
파일명으로 Native와 WASM에서 따로 렌더링하고 해당 경로의 결과를 저장합니다.

동일 원본의 이슈 #8942 Print PDF 세 개는 SHA-256이 서로 다르지만 모두 한컴 2020
11.0.0.9136의 one-up 출력입니다. PDFium으로 전체 한 쪽을 96 DPI와 300 DPI에서 각각
래스터화했을 때 해상도별 RGB 바이트가 일치했습니다. 두 별칭의 기준은
`samples/issue8942/data-only-hwpx.hwpx`의 인쇄 작업으로 고정했습니다. 두 경로와 기준 원경로의 v0.9.1 Native 및 WASM
출력도 backend별 PNG 바이트와 TSV가 일치했습니다.
[원격 인쇄 작업 기록](https://github.com/edwardkim/rhwp/blob/2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0/mydocs/pr/assets/bongseop-kim-20261112/hancom-jobs.json)

상류 재현 가이드가 같은 행에 명시한 원본·PDF는 별도 무결성 TSV의 경로·PR·역할과 각 파일의 SHA-256을 대조합니다. 일치한 쌍은 `reproduction_leads`에 기록하며 새 인쇄 전에 기존 Print 출처를 검토합니다.

PDF 옆의 `.provenance.json`에 원본·PDF 해시, 작업 ID, 빌드, 인쇄 방식, 출력 크기가 남아 있으면 실제 파일과 대조합니다. 전처리 기록이 빠진 쌍은 `review_paired_files`에서 확인할 수 있습니다. 상태 필드가 없는 보관본에는 `recorded_status: unrecorded`를 표시합니다.

PR 검증 보고서(`*_validation.json`)의 `sha256` 목록에 HWP/HWPX 경로 한 개와 PDF 경로 한 개가 있으면, 고정 인벤토리 원본 해시와 실제 PDF 해시를 대조합니다. 일치한 자료는 기존 파일 쌍 검토 대상으로 표시합니다. Print 방식과 전처리는 영수증에서 별도로 확인합니다.

검토 기록이나 표본 README가 다른 이름의 PDF를 명시하면 `corpus/documented-pdf-leads.json`에 원본과 PDF의 경로·SHA-256, 출처 문서와 SHA-256을 기록합니다. 실행 manifest를 함께 지정한 행은 그 안의 원본·PDF 경로와 두 SHA도 검사합니다. 이 경로는 기존 PDF를 찾아 검토하는 데 사용하며, Print 영수증이나 측정 점수를 생성하지 않습니다.

`paired_file_leads`에는 upstream 쪽별 시험지 fixture와 보존된 전쪽 비교 TSV에서
입력 경로·입력 SHA-256·보관 PDF 경로와 SHA-256이 일치한 쌍이 들어갑니다. 각 쌍은
쪽수와 출처 표를 보존합니다. Git에 보존한 파일과 과거 실행 경로가 다르면
`relocated_execution_tables`에서 그 기록을 찾을 수 있습니다. 주간 검사는 실제 PDF의
쪽수까지 대조합니다. 기존 원본에 독립 Print 작업과 출력 조건을 연결하는 데 이 목록을
사용합니다. 릴리즈의 실측은 해당 엔진의 렌더러 원장에서 확인합니다.

PR 증적의 `inputs.tsv`에서 양쪽 파일의 고정 경로와 실제 SHA-256이 일치하면
`archived_input_leads`에 PDF와 출처 표를 남깁니다. 표에 바이트 수가 있으면 함께 대조하고,
쪽수가 있는 경우에만 기록합니다. 같은 입력에 서로 다른 PDF가 지정되면 이 단서는 보류합니다.
리뷰어는 인쇄 작업과 출력 조건을 확인한 뒤 해당 쌍의 측정 편입 여부를 결정합니다.

한/글 2022 수동 인쇄 기록은 파일명과 별도로 구분합니다. 회귀 검사에 명시된 원본·PDF·쪽수와 한 쪽씩 인쇄한 기록, 같은 PR의 무결성 표에 보존된 두 파일의 해시, 실제 PDF의 작성 프로그램·드라이버·쪽수 및 문서 자체 조판 세대를 대조합니다. 이 검사를 통과한 입력도 해당 릴리즈를 두 렌더러로 실행한 뒤에 실측 범위에 반영합니다.

## Replay one reference page

문서·쪽 표에서 재현 정보를 열면 선택한 실행 ID·시도·문서·쪽에 해당하는 Native와 WASM 명령이 나옵니다. 대시보드 저장소의 현재 체크아웃에서 실행합니다. `RHWP_ENGINE`은 재현 정보의 `engine_sha`로 체크아웃한 rhwp 경로이고, `REPLAY_WORK`는 로컬 결과를 저장할 경로입니다.

공개 실행과 같은 환경을 구성할 때는 해당 실행의 producer SHA에서 추적 워크플로가 설치한 컴파일러·브라우저·글꼴·PDF 도구 버전을 확인하세요. [추적 워크플로](../.github/workflows/track-cohort.yml) 엔진 체크아웃에서 다음 명령으로 실행물을 준비합니다.

```sh
cargo build --locked --release --bin rhwp --features native-skia
sh scripts/wasm-pack-locked.sh --target web --release
npm ci --prefix rhwp-studio
```

대시보드에서 복사한 명령은 해당 실행의 원본과 한컴 Print PDF 및 글꼴을 회수하고 입력 해시와 PDF 쪽수를 확인한 뒤, 96 DPI·2px 조건에서 지정한 한 쪽을 다시 렌더링합니다. 결과 디렉터리의 `replay.json`에는 공개 점수와 로컬 점수, 실행물 해시와 결과 파일 경로가 담깁니다. 운영체제·시스템 글꼴·빌드 환경이 다르면 같은 엔진 SHA에서도 출력이 달라질 수 있습니다. 공개 결과에 점수가 없는 쪽은 `archived_score`가 `null`입니다.

### 새 샘플의 기준 PDF 요청

**New sample Print tickets**는 매일 10:37(한국시간)과 수동 실행 시 rhwp의
`devel`을 고정해 조사한다. 최초 조사 기준은 `corpus/print-acquisition.json`의
`base_revision`이다. 그 이후 추가되었거나 내용이 달라진 현재 경로를 매번 다시
대조하므로, 새 커밋에 영수증만 등록된 경우에도 기존 요청을 정리한다.
기존 고정 표본의 미처리 목록은 `corpus/print-acquisition.tsv`에서 조회한다.

대시보드 저장소의 열린 **새 샘플 기준 PDF 요청 #** 이슈 본문에는 JSON이 있다.
GitHub MCP로 이슈를 읽어 `revision`의 원본을 가져오고, 전송할 수 있는 항목의
`source_sha256`을 대조한 뒤 각 `path`와 `engine`을 한컴 변환 작업자에 전달한다.
`request_key`는 같은 경로·내용·엔진의 고정 식별자다. 티켓 번호나 배열 순서는
바뀔 수 있다. 완료·진행 중인 키와 서버 작업 ID를 작업자 저장소에 보존한다.
작업자는 새 요청을 제출하기 전에 최신 열린 목록과 기존 작업 상태를 확인한다.
원본 전송 승인과 서버 접근은 변환 작업자의 설정을 사용한다.

rhwp에는 이 흐름에 사용할 MCP 클라이언트가 있다. 각 승인된 항목에 대해 고정
커밋을 체크아웃한 rhwp 폴더에서 아래 명령을 호출한다. 모든 항목에 같은 영구
작업 상태 폴더를 사용한다. 인쇄 결과를 검증하고 upstream 영수증 색인에 등록하면
다음 조사에 반영된다. 인쇄를 마친 결과가 대시보드 실측에 들어가려면 해당 원본도
측정 인벤토리의 편입 조건을 충족해야 한다.

```sh
python3 tools/refresh_oracle_pdfs.py --source "$SOURCE_PATH" \
  --approved-source-sha256 "$SOURCE_SHA256" --print-engine "$ENGINE" \
  --server-url "$PRINT_SERVER" --env-file "$PRIVATE_ENV" --rhwp "$RHWP" \
  --job-state-dir "$PRINT_STATE" --receipt-dir "$RECEIPTS"
```

요청 수가 많으면 이슈가 나뉜다. 조사 결과가 그대로면 열린 이슈를 그대로 사용하며,
대상이 사라진 묶음은 닫는다. 실행의 `print-requests` 산출물에는 전체 요청과 보류
경로·사유가 들어 있다. 프로필 미확인과 인쇄 근거 충돌은 보류 목록에서 검토한다.
