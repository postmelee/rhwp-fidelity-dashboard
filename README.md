# rhwp fidelity dashboard

독립 Hancom Print PDF를 기준으로 rhwp의 **WASM Canvas2D와 Native Skia** 렌더링 결과를 비교하는 공개 대시보드입니다. 고정된 upstream commit에서 두 경로를 새로 빌드하고, 같은 문서·쪽·측정 계약의 결과를 나란히 제공합니다.

**[대시보드 열기](https://postmelee.github.io/rhwp-fidelity-dashboard/)** · [문서 안내](docs/README.md)

기준 인벤토리는 rhwp `2f4f60fb`의 HWP/HWPX 원본 3,800경로입니다. 대시보드는 선택한 엔진 SHA에 대해 정답지가 검증된 경로, 측정 대상, 백엔드별 완료, 양쪽 전쪽 완료를 각각 표시합니다. 검증된 정답지가 없거나 쪽수가 다른 경로도 인벤토리에 남습니다. 최신 범위와 실행 결과는 공개 [측정 원장](https://postmelee.github.io/rhwp-fidelity-dashboard/summary.json)에서 확인할 수 있습니다.

4개 문서의 각 1쪽은 생산 경로가 동작하는지 확인하는 smoke 표본입니다. 쪽별 충실도는 동일한 한컴 Print PDF를 기준으로 96 DPI·2 px 픽셀 허용 범위의 raw 실루엣 일치율로 표시합니다. 점수와 측정 범위는 별도로 집계합니다.

## 사용

개요에서 안정 릴리즈 또는 `devel`의 엔진 SHA를 선택하세요. 비교 탭에서 같은 문서·쪽의 Canvas2D와 Skia 결과를 대조하고 문서·쪽 상세에서 실패 이유, 직접 링크, 입력 해시와 재현 명령을 확인할 수 있습니다. 실제 렌더러 간 직접 비교와 PR 전후 비교 증거는 각각 해당 실행의 범위와 함께 표시합니다.

GitHub Actions는 안정 릴리즈와 `devel`을 추적하고, 새로 검증된 Print 자료가 추가되면 해당 엔진의 측정 범위를 갱신합니다. 안정 릴리즈 작업을 수동으로 시작할 때는 **Track receipt cohort**에서 `stable`을 선택하거나 다음 명령을 실행하세요.

```sh
gh workflow run track-cohort.yml -R postmelee/rhwp-fidelity-dashboard -f track=stable -f distributed=true
```

태그나 40자리 SHA를 지정한 소규모 smoke 실행에는 별도의 **Fidelity** 워크플로를 사용합니다. 인벤토리, 측정 실행과 원장 보관 방법은 [운영 문서](docs/OPERATIONS.md)에 있습니다.

## 문서

- [측정 방법과 비교 지표의 한계](docs/METHODOLOGY.md)
- [정답지·글꼴·corpus 확장](docs/CORPUS.md)
- [운영·수동 실행·개발 명령](docs/OPERATIONS.md)
- [자동화 설계·영구 기록·배포 복구](docs/ARCHITECTURE.md)
- [실제 실행과 검증 기록](docs/VERIFICATION.md)
