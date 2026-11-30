# 아키텍처와 신뢰 경계

1. **resolve**는 6시간마다 GitHub REST stable release 목록을 끝까지 페이지네이션하고 draft/prerelease를 제외합니다. 최신 안정 릴리즈에 해당 identity의 시도가 없으면 먼저 선택합니다. 그다음 과거 미시도 릴리즈를 published time/id 순서로 처리합니다. 과거 unsupported release도 누락시키지 않고 실패/미지원 결과를 남깁니다. 미측정 release를 실패 재시도보다 우선합니다. 모든 release에 기록이 있으면 failed/partial 중 가장 오래전에 시도한 항목을 다시 측정하며, 같은 immutable identity의 보존된 시도가 총 3회에 이르면 자동 재시도를 멈춥니다. 완주한 quality alert는 실행 실패로 재시도하지 않습니다.
2. 이미 관측한 tag도 actual commit까지 다시 해석합니다. annotated tag chain을 지원하며 재태깅된 SHA는 별도 기록입니다. 수동 tag/40자리 SHA는 재시도할 수 있습니다. main push는 기존 원장으로 Pages만 갱신합니다. 일정 실행과 수동 실행은 측정 workflow가 담당합니다.
3. **measure**는 쓰기 권한 없는 별도 runner에서 `edwardkim/rhwp` **전체 소스**를 exact commit SHA로 checkout합니다. Visual Sweep 일부 파일을 떼어 복사하지 않습니다. 같은 checkout에서 Native CLI와 fresh WASM을 빌드합니다.
4. 각 문서/backend의 1페이지 smoke가 완료되면 전쪽을 새 출력 디렉터리에서 측정합니다. Native와 WASM 각각 독립 PDF와 비교하며 서로를 golden으로 사용하지 않습니다.
5. **record**는 새 trusted checkout에서 JSON whitelist를 검증하고 run ID/attempt별 기록을 `data` branch에 append합니다. 동일 기록의 다른 내용 덮어쓰기를 거부합니다. upstream HTML, 이미지, 문서, 폰트, render tree 및 raw 진단 파일은 배포하지 않습니다.
6. **Pages** workflow는 원장 읽기와 배포 권한만 가지고 사이트를 생성합니다. main push와 Pages 수동 실행은 이 경로만 실행합니다. Fidelity도 측정을 기록한 뒤 또는 재사용할 때 같은 게시 workflow를 호출합니다. ledger 저장 후 Pages가 실패한 경우 다음 poll이 재측정 없이 배포를 복구합니다. 14일 artifact는 전달 수단이고 영구 history는 data branch입니다.

측정 producer fingerprint는 core, adapter 및 Fidelity의 measure job 정의를 해시합니다. 사이트, Pages 배포, 릴리즈 선택 변경은 측정 identity에 영향을 주지 않습니다. 한 개의 검증된 기존 fingerprint는 해당 producer 내용과 동일한 새 fingerprint로 선택 단계에서만 해석합니다. 예전 JSON의 fingerprint와 시도 수는 보존됩니다.

안정 릴리즈 예약 측정과 별도로 `corpus/pr-evidence/`에 검토한 upstream PR 증적을 보존합니다. 첫 Render Diff 가져오기는 run/job/attempt와 ZIP의 GitHub SHA-256을 고정합니다. 원본 JSON의 판정과 빌드·브라우저 소비 영수증을 읽고, 파일 경로와 SHA-256을 숫자 원장에 남깁니다. 증적은 렌더러 비교와 실행 이력에서 열 수 있습니다. 릴리즈 선택과 cohort 집계의 입력은 기존 릴리즈 원장입니다.


## Track 측정의 문서 분할

devel과 안정 릴리즈의 Track 계획 job은 이번 실행에 필요한 pilot·expanded 문서를 `track-shards.json`에 기록합니다. 각 단계에서 문서 ID순으로 최대 128쪽씩 묶고 이를 초과하는 한 문서는 한 묶음으로 처리합니다. 이미 검증되어 재사용하는 단계는 계획에서 빠집니다.

측정 job은 엔진 checkout 전에 같은 artifact ID의 `track-intake.json`과 계획을 가져옵니다. job 출력의 SHA-256과 고정 입력으로 다시 만든 계획을 모두 대조합니다. 같은 실행에서 재시도할 때는 원래 계획의 attempt를 사용합니다. 작업자용 입력은 이 검사를 통과한 뒤 `track_shards.py verify <intake> <plan> --stage expanded --shard 0 --output corpus/manifest.json`으로 추출할 수 있습니다. shard 번호는 단계마다 0에서 시작합니다.

이 계획은 작업 범위를 나타냅니다. 측정 완료와 점수는 각 backend의 실제 산출물을 보존한 원장에서 집계합니다. 기본 경로는 단일 측정 job이며, 수동 입력 또는 저장소 변수로 분산 경로를 선택할 수 있습니다. 분산 경로는 한 번 빌드한 실행물과 고정된 계획을 독립 runner에 전달합니다. 원장 보관 전에 각 숫자 파일을 실제 생산 workflow·job·attempt와 업로드 시간에 연결하고 ZIP 및 원문 SHA-256을 대조합니다. 판본 4에 기록되는 worker별 재현 조건과 중단 복구 절차는 [운영 문서](OPERATIONS.md)에 있습니다.

## 빌드 산출물의 runner 간 전달 검증

`Verify build handoff`는 고정된 v0.9.1의 두 쪽짜리 Print 문서 하나를 사용합니다. 첫 runner가 측정한 Native 실행 파일, WASM, JS와 배포 고지를 하루 동안 전달하고 두 번째 runner가 별도 checkout에서 같은 두 쪽을 다시 그립니다. 원본·정답 PDF·글꼴은 각 runner에서 해시를 대조해 따로 받습니다. 성공 조건은 실행물과 lockfile 해시, 두 backend의 쪽수·점수 및 실제 TSV 바이트가 모두 일치하는 것입니다. 수치 보고서에는 두 runner의 환경 해시를 각각 보존합니다. 이 검증은 샤드 작업자 도입을 위한 재현성 실험이며 공개 coverage는 Track 실측 원장에서 계산합니다.

## 보안

Actions commit SHA pin, checkout `persist-credentials:false`, 최소 job 권한과 분리된 Pages OIDC를 사용합니다. ref를 환경변수로 전달하고 shell에 삽입하지 않습니다. tag chain, 경로 이탈/symlink, 고정 asset origin과 hash, 고정 HWP·HWPX·PDF당 최대 100 MiB, 기타 자산당 최대 32 MiB, 결과 JSON 최대 8 MB, 타입·범위·NaN, 중복/누락 페이지 및 public field whitelist를 검사합니다. data branch를 코드로 checkout하거나 실행하지 않습니다.

upstream contributor gate 결과에는 원래 PR, 측정 범위와 조건을 표시합니다. 릴리즈 측정에는 이 dashboard의 producer와 실제 실행 결과를 사용합니다. 기존 Print 자료는 새 한컴 인쇄 없이 재사용합니다. 전체 workflow 취소 또는 publisher 인프라 장애는 실측 성공으로 표시하지 않습니다.


[운영](OPERATIONS.md) · [측정 방법](METHODOLOGY.md) · [문서 목록](README.md)
