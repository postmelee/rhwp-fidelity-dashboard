# 측정 방법과 결과 해석

아래 Native/WASM 빌드 명령은 Actions runner가 exact SHA로 checkout한 **upstream rhwp 디렉터리**에서 실행합니다. 대시보드 저장소의 로컬 페이지 검증 명령은 [운영 문서](OPERATIONS.md)에 있습니다.

- 4문서 smoke 검사의 원본/PDF snapshot: `67b4ff8d3a55e5bb50c46a44315de749a4ef07a7`의 contributor catalog. 측정 엔진 SHA는 매 실행 별도로 resolve하므로 corpus 파일 버전과 혼동하지 않습니다.
- Native: `cargo build --locked --release --bin rhwp --features native-skia`.
- WASM: upstream `scripts/wasm-pack-locked.sh --target web --release`; `npm ci --prefix rhwp-studio`.
- Fontconfig/Freetype, Poppler, Pillow, PDFium, fonttools, Rust/WASM, Node/Chrome을 사용합니다. 실제 실행 환경·설치 및 공급 font inventory, native/WASM/lockfile fingerprint를 보존합니다. 측정 후 environment fingerprint에는 upstream의 실제 font_supply/native_webfont_fallback provenance와 export receipt hash도 포함합니다.
- CLI flag static probe 및 runtime `--help`를 확인합니다. `--file-target KEY DOC PDF`, `--out`, `--rasterizer png`, `--silhouette-only`, `--dpi 96`, `--compat`를 명시합니다. WASM에는 `--wasm-pkg`를 전달합니다.
- 영수증 측정의 `reference-print-v1` 계약은 한컴 2020·2022 Print에 `--compat 2022`, 한컴 2024 Print에 `--compat 2024`를 양쪽 렌더러에 전달합니다. 제품 이름이 “desktop Print”로 남은 등록 자료는 원본·PDF 해시에 연결된 upstream 감사 또는 측정 기록의 조판 세대를 확인합니다. 이전 계약의 원장은 당시 실행한 저장 세대 또는 기본값 2022를 유지합니다. [rhwp Visual Sweep 가이드](https://github.com/edwardkim/rhwp/blob/981ce66b4183b13c1a3b5907e04a8969c8c42034/mydocs/manual/verification/visual_sweep_guide.md#기준-print와-같은-조판-세대)
- 현재 font environment는 upstream 기여자 검사와 동일하게 **명시적 substitution 없음**이며 공개 웹폰트를 공급합니다. `font_environment.path=null`이 이 계약을 나타냅니다. 검증된 별도 mapping을 등록하면 `--font-environment`를 전달할 수 있습니다.
- 공개 WOFF는 upstream과 같은 fonttools 방식으로 실행기에서 결정적으로 TTF container로 변환합니다. 원본 SHA, 변환 도구 버전, 변환 후 font inventory를 구분합니다.
- issue8957의 자간 표본과 연결 그림 표지 3종은 글꼴 공급 조건을 함께 확인해야 합니다. 한컴 대조 기록에는 별도 공급된 딸기 글꼴의 SHA-256이 있습니다. 대시보드는 공개 글꼴 구성으로 렌더링하므로, 같은 파일과 PDF를 사용해도 측정값에는 글꼴 공급 차이가 포함될 수 있습니다. [원본 글꼴·Print 기록](https://github.com/edwardkim/rhwp/blob/2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0/mydocs/pr/assets/issue8957/tracking/README.md)
- 추적 워크플로는 검증된 실행물을 재사용할 수 있습니다. 안정 릴리즈의 기존 측정 단계를 연결하려면 입력·쪽 범위·빌드·환경·측정 계약과 원장 해시를 대조합니다. [단계별 재사용 조건](release-stage-reuse.md)


## 지표 해석

릴리즈와 devel의 실측률은 고정 인벤토리 전체 경로 중 해당 실행에서 두 백엔드가 한컴 Print와 대조를 마친 경로의 비율입니다. 경로·실행·쪽별 분모는 [corpus 설명](CORPUS.md)에 있습니다. PR 증거는 실제 검사한 tree와 run/attempt에 연결해 실행 이력에서 조회합니다.

Raw silhouette는 96dpi, RGB 232 ink threshold와 2px dilation tolerance의 모양 겹침 보조값입니다. 의미 정확도, 미세 수식/글자 검증이나 Hancom 완전 호환 인증이 아닙니다. 단일 정확도% 대신 measured/target/failed/skipped 문서·페이지, unmeasured pages, page-count mismatch, median/nearest-rank P10/min/below90를 표시합니다. 각 run/backend 내 페이지 단위 집계입니다.

exit 1은 완전한 manifest·페이지 목록·PDF 쪽수 계약이 확인되면 quality alert로 보존합니다. 그 외 실행 실패는 failed/partial입니다. 누락 데이터는 0이나 100으로 대체하지 않습니다. latest attempted와 last complete는 별도로 표시합니다.

현재 corpus hash에 해당하는 실행만 화면에 보이고, 이전 빈 corpus 등의 기록은 data branch에 보존합니다. 재배포는 원래 시각·환경의 과거 결과를 다시 보여 줄 뿐이며 현재 runner/build와 동등하다는 뜻이 아닙니다. 현재 환경에서 다시 실측하려면 workflow_dispatch에 tag 또는 SHA를 명시하세요. identity의 선언된 코드·corpus·font 계약과 실제 실행 후 environment/build fingerprint를 구별합니다. JSON은 engine/dashboard SHA, source ref/type/time, protocol, corpus/font/adapter fingerprint와 실제 environment/build fingerprint를 제공합니다.


## Canvas2D와 Skia 비교 화면

WASM Canvas2D는 측정 SHA에서 새로 빌드한 browser Canvas2D 경로이며 Native Skia는 native-skia feature로 빌드한 CLI 경로입니다. 같은 브라우저의 렌더러만 교체하는 실험이 아니므로 실행 환경과 글꼴 공급 차이가 영향을 줄 수 있습니다.

비교표는 같은 immutable 실행의 동일 원본·golden·페이지·compat·font 계약·protocol만 사용합니다. 두 문서 모두 complete이고 rendered/golden/manifest 쪽수가 맞아야 나란히 점수를 표시합니다. Skia minus Canvas2D는 두 Hancom 대비 silhouette 점수의 차이이며 두 렌더러 이미지의 직접 유사도 또는 성숙도 비율이 아닙니다. 미완료·쪽수 불일치 결과는 비교표에서 unavailable이고 개별 상세에는 남습니다.

각 실행의 요약과 문서·페이지 상세는 열 제목으로 정렬할 수 있습니다. 쪽수 일치율은 쪽수를 아는 문서 중 같은 문서의 비율이고, 쪽수 미상 문서를 별도로 표시합니다. PR의 Render Diff는 기록된 두 트리와 해당 쪽의 출력 변화를 보여 줍니다. 백엔드 간 직접 픽셀 비교에는 같은 쪽의 두 백엔드 이미지와 비교 조건이 필요합니다. 허가 없는 원본 및 이미지는 게시하지 않습니다.

## 릴리즈 탐색과 추가 지표

상단 선택기는 관측한 최신 안정 릴리즈를 먼저 보여 주고, 기록된 안정 버전을 숫자 순으로 정렬합니다. 같은 태그라도 SHA가 다르면 각각 표시합니다. 개요·렌더러·문서 탭은 선택한 SHA의 최근 완료 실행을 사용하고, 완료 기록이 없으면 가장 최근 시도를 보여 줍니다. 특정 실행 링크에서는 그 실행을 직접 검토할 수 있습니다. 실행 이력에서 모든 버전을 펼칠 수 있습니다.

개요의 ‘두 렌더러가 90% 이상인 쪽’은 동일 실행에서 쪽수까지 확인한 비교 가능 페이지가 분모입니다. 측정 범위는 별도로 전체 대상 대비 비교 가능 페이지 수로 표시합니다. 쪽수 일치의 분모는 각 백엔드에서 두 쪽수를 모두 아는 문서입니다. 미측정 릴리즈에는 과거 버전의 수치를 이월하지 않습니다.

| 추가 증거 | 해석 및 연결 조건 |
|---|---|
| [Oracle Public Advisory](https://github.com/edwardkim/rhwp/blob/c198dc3ef167df9b84b6825606e98f618fb628f7/.github/workflows/oracle-public-advisory.yml) | 더 넓은 표본의 조판 충실도를 볼 첫 후보입니다. 해당 엔진 SHA, 승인된 원본/PDF 짝, 실제 완료 verdict와 범위를 확인한 뒤 MATCH/(MATCH+MISMATCH), 오류·미짝·미측정 수를 별도로 표시할 수 있습니다. 이 CI는 쪽수를 비교하며, 렌더 픽셀은 검사하지 않습니다. |
| [시각 검증 정책](https://github.com/edwardkim/rhwp/blob/c198dc3ef167df9b84b6825606e98f618fb628f7/mydocs/manual/verification/visual_verification_governance.md) | 동일 조건 base/head를 확보하면 백엔드별 2%p 초과 하락 페이지 수와 최대 하락폭을 표시할 수 있습니다. 보호 쪽의 98%와 직접 판독은 지정 조건과 증거가 필요합니다. |
| [fidelity_compare](https://github.com/edwardkim/rhwp/blob/c198dc3ef167df9b84b6825606e98f618fb628f7/tools/fidelity_compare/README.md) | 텍스트 누락·중복·다른 쪽 배치 후보와 검토 완료 건수를 구분하면 실루엣이 놓치는 작은 오류를 설명할 수 있습니다. |
| [Render Diff](https://github.com/edwardkim/rhwp/blob/c198dc3ef167df9b84b6825606e98f618fb628f7/.github/workflows/render-diff.yml) · [Full Renderer Sweep](https://github.com/edwardkim/rhwp/blob/c198dc3ef167df9b84b6825606e98f618fb628f7/.github/workflows/full-renderer-sweep.yml) | 동일 조건으로 두 트리가 그린 페이지 수, 허용차 초과 페이지 수, fallback을 검증하면 내부 출력 경로의 일관성을 별도로 표시할 수 있습니다. Full Renderer Sweep은 수동 실행이며 각 아티팩트의 실제 비교 대상을 확인해야 합니다. |

## PR 제출 시 Visual Sweep TSV 재사용

[postmelee의 rhwp PR #9024](https://github.com/edwardkim/rhwp/pull/9024)에는 동일한 HWPX에 대한 [Native TSV](https://github.com/edwardkim/rhwp/blob/39a3774de60c81a3b803d158c044ddc195733eb6/mydocs/pr/assets/issue8946/stage10-20261114/original/head/hwpx-native.tsv), [WASM TSV](https://github.com/edwardkim/rhwp/blob/39a3774de60c81a3b803d158c044ddc195733eb6/mydocs/pr/assets/issue8946/stage10-20261114/original/head/hwpx-wasm.tsv), [입력·producer와 base/head 대조 기록](https://github.com/edwardkim/rhwp/blob/39a3774de60c81a3b803d158c044ddc195733eb6/mydocs/pr/assets/issue8946/stage10-20261114/README.md)이 있습니다. 각 TSV의 `page`는 1~763입니다. `silhouette_raw_match_percent` 표시값의 최저는 Native 18쪽 96.35%, WASM 757쪽 99.56%입니다. 두 최저값의 차이로 같은 쪽의 렌더러 차이를 계산할 수 없습니다. 페이지 번호로 결합해야 합니다.

| 재사용 목적 | 필요한 증거와 집계 |
|---|---|
| PR 후보의 한컴 대비 결과 조회 | PR과 증적 커밋, 실제 측정한 소스·실행물, 원본·Print PDF 해시, backend·profile·DPI·글꼴·쪽 범위를 연결합니다. TSV의 원래 열 이름과 정밀도를 보존하고 미수집·누락·중복 쪽을 표시합니다. |
| PR 회귀 검토 | 같은 backend에서 조건이 일치하는 base와 head를 쪽별 대조합니다. 2%p 초과 하락 쪽 수와 최대 하락폭을 표시합니다. 경계값은 원 정밀도 자료로 판정하며 반올림된 TSV만 있으면 판정을 보류합니다. |
| 릴리즈 측정 재사용 | 측정한 tree, 실행물, 입력 및 실행 계약이 해당 릴리즈와 일치하는 쪽만 연결합니다. 이 예시의 행은 PR 증적으로 열람하며 릴리즈 coverage는 기존 측정 원장에서 계산합니다. |

[운영](OPERATIONS.md) · [문서 목록](README.md)
