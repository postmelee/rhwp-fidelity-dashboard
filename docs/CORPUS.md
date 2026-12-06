# Corpus와 정답지

`corpus/manifest.json`의 실제 4개 항목을 schema 예제로 사용하세요. 원본과 독립 Hancom Print PDF의 실제 대응, source snapshot, SHA-256, 쪽수, compat, font 계약과 사용 근거를 먼저 확인해야 합니다. 이름이 비슷하거나 같은 저장소에 있다는 이유만으로 승인하지 않습니다.

`publication.approved`는 기록한 근거에 따른 측정 사용과 허용 metadata 게시만을 뜻합니다. `raw_files:false`가 필수이며 원본/폰트 재배포 허가로 확대하지 않습니다. font의 `usage_approved`도 실행기 사용 범위입니다. 이 프로젝트는 original document, PDF, font 파일을 배포하지 않습니다.


Smoke 검사는 upstream contributor gate의 4개 문서·각 1쪽을 실행합니다. 4/4는 이 검사의 완료 건수입니다. 릴리즈와 devel에서 측정할 문서는 검증된 Print 영수증과 추가 등록 자료로 구성합니다. 기존 독립 Hancom Print PDF를 재사용하며 파일을 다시 출력하거나 재배포하지 않습니다. PDFium은 upstream 계약과 같은 pypdfium2 5.13.0을 사용합니다.

- [고정 manifest](../corpus/manifest.json)
- [4개 페어와 공개 사용 근거](../corpus/PROVENANCE.md)
- [upstream oracle resolver 재사용과 누락 PDF 검토](../corpus/ORACLE_CATALOG.md)
- [측정 계약](METHODOLOGY.md)
- [문서 목록](README.md)

## 전체 원본 인벤토리

`summary.json`의 `corpus_inventory`는 네 루트에 있는 모든 HWP/HWPX 경로와 고유 Git blob을 집계합니다. [고정 인벤토리](../corpus/inventory-summary.json)의 기준은 rhwp `2f4f60fb`의 원본 3,800경로(고유 Git blob 3,651개)입니다. 동일한 바이트를 여러 경로가 가리키면 각 경로의 상태를 추적합니다.

- **정답지 준비율**은 측정에 쓸 원본·Print PDF·인쇄 근거를 검증한 경로 수를 전체 경로 수로 나눕니다.
- **실측률**은 선택한 엔진의 한 실행에서 두 백엔드 모두 비교를 마친 원본 경로 수를 전체 경로 수로 나눕니다. 정답지 대기와 렌더 실패도 분모에 남습니다.
- **쪽별 충실도**는 해당 페이지의 렌더 이미지와 한컴 기준 이미지에서 잉크 모양이 겹치는 정도입니다. 결과를 읽을 때는 엔진 SHA, 비교한 쪽 수와 두 백엔드의 쪽수 일치 여부를 함께 봅니다.

[전체 인벤토리](https://postmelee.github.io/rhwp-fidelity-dashboard/corpus-index.html)에서 경로를 찾고 [릴리즈·devel 실행 목록](https://postmelee.github.io/rhwp-fidelity-dashboard/cohort-runs.json)에서 버전별 실제 비교 범위를 확인할 수 있습니다.

해당 Git 커밋과 객체를 읽을 수 있는 rhwp 저장소에서 아래 명령으로 전체 행을 재생성할 수 있습니다. 명령은 고정 커밋의 Git 객체를 읽습니다.

```sh
python3 scripts/corpus_inventory.py /path/to/rhwp --rows /tmp/rhwp-inventory.json --check
```

각 행에는 원본 경로, blob, 동일 blob을 가리키는 경로 수, 일반 회귀 보류, 검사 축별 이관과 추적 이슈, 쪽수 기준표 등록, resolver 수집 범위와 지정한 영수증의 감사 결과가 있습니다. 빈 이관 목록은 해당 원장의 이관 기록이 없다는 뜻입니다. 빈 영수증 목록은 해당 묶음에 증거가 없다는 뜻입니다. Pages에는 루트별 합계와 검증 건수를 공개합니다.

## Historical PDF candidates

The [historical candidate ledger](../corpus/historical-print-candidates.tsv) preserves the 2,228 source paths from the original review on corpus `2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0`. It lists each candidate PDF, the hashes and page count observed in that tree, a source-level status, a pair-level status, and available evidence paths. The corpus inventory page also links to the TSV. One source has multiple rows when several PDFs remain possible.

One source is `admitted` with the matching PDF from the existing measurement corpus. The remaining statuses describe the evidence still needed.

| Source status | Paths | Evidence required |
| --- | ---: | --- |
| `admitted` | 1 | Registered source and PDF hashes with the same page count |
| `need_pair_evidence` | 1,529 | An independent record linking the exact original bytes to the PDF |
| `review_print_origin` | 681 | A qualifying independent Hancom Print record |
| `review_print_job` | 15 | Fields missing from the archived Print job evidence |
| `review_alias` | 2 | Proof that the reference applies to each source path |

The 15 job records account for 241 PDF pages. In the nine PR #7487 pairs, the recorded one-up mode, build and file hashes agree, while the preserved record omits the explicit print method. The six reference-table rows name method 0. One has a separately preserved account of its Hancom build and mode. Runtime and download evidence is still incomplete for admission.

The queue also retains six original files from the archived PR #6481 review, with 88 PDF pages in total. The review records service engine 2020, and all six PDFs identify their creator as Hwp 2022. The held evidence identifies each original, PDF, and job by its hashes and ID. The actual product build and one-up Print settings still need verification. Two N-up entries in the same review used private originals. [Archived job table](https://github.com/edwardkim/rhwp/blob/2f4f60fbffa1cbed1d7baa8b6d36f40f0940dee0/mydocs/pr/archives/pr_6481_planet6897_visual_sweep.md#%EC%9B%90%EB%B3%B8-%EB%B0%8F-%EA%B8%B0%EC%A4%80-pdf-provenance)

To regenerate, download `candidate-print-review.json` from the [original queue](https://github.com/postmelee/rhwp-fidelity-dashboard/actions/runs/46456048391) and the [follow-up queue](https://github.com/postmelee/rhwp-fidelity-dashboard/actions/runs/46600871122). Call `python3 scripts/candidate_pair_ledger.py BASELINE CURRENT corpus/track-additions.json corpus/historical-print-candidates.tsv` with those two reports. The committed TSV preserves the results after the workflow artifacts expire. The measurement cohort continues to use the verified receipt intake.

## 인벤토리 버전 비교

[원본 인벤토리 이력](https://postmelee.github.io/rhwp-fidelity-dashboard/source-inventories.html)은 게시 시점의 upstream devel과 공개 실행 원장에 등장하는 엔진 커밋을 최초 표본과 비교합니다. 추가·삭제는 경로를 기준으로, 변경은 같은 경로의 Git blob 또는 파일 모드를 기준으로 집계합니다. 해당 엔진으로 실행한 고정 표본의 실측률은 각 실행 페이지에서 확인할 수 있습니다.

각 커밋에는 Git tree와 인벤토리 파일의 링크가 있습니다. 파일명은 JSON 원문 전체의 SHA-256입니다. 각 행의 키는 UTF-8 저장소 상대 경로의 SHA-256이고 값은 Git blob ID와 모드입니다. 같은 경로와 바이트를 가진 인벤토리는 같은 JSON 파일을 가리킵니다. 경로 이름은 해당 커밋을 보유한 upstream 저장소에서 다음 명령으로 대조할 수 있습니다.

```sh
python3 scripts/corpus_inventory.py /path/to/rhwp --source-snapshot FULL_COMMIT_SHA --rows inventory.json
```

## Full acquisition worklist

The [worklist](../corpus/print-acquisition.tsv) joins the fixed 3,800-path audit and newly added paths by exact path, Git blob and input SHA-256. The [snapshot counts](../corpus/print-acquisition.json) record its source and reference revisions. Current readiness uses the validated ledger and tracked Print pairs. Published score coverage uses the selected measurement cohort.

An HWP path with a different filename can reuse a reviewed Print receipt after checking both frozen source hashes and verifying that links and scripts have their blank defaults, images are embedded, and the ordinary HWP5 sections have no dynamic fields or OLE objects. The [Cloud score records](../corpus/cloud-print-measurements.json) name the original Print path and carry fresh per-backend score and manifest hashes for the alias. An older receipt's unrecorded preprocessing remains marked as such.

To reproduce the worklist, export the source snapshot with `scripts/corpus_inventory.py --source-snapshot`, use `registered-print.json` from the baseline worklist, and run `tools/oracle_public/plan_print_sources.py` on rhwp for the baseline and expanded commits. Pass those three JSON files and an output directory to `scripts/print_acquisition_snapshot.py`.
