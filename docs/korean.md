# NVForever 한국어 ESM 설정

이 브랜치의 ESM 전용 패쳐는 게임 데이터만 번역하며 엔진, 런처, UI, 폰트 및 INI는 수정하지 않습니다. 이전 커스텀 엔진 배포는 기존 릴리즈에 보존됩니다.

한글 표시는 UTF-8/CP65001 및 CJK/한글 렌더링을 지원하는 NVForever 빌드가 필요합니다. 공식 지원은 관련 PR [#6483](https://github.com/LootJunkieAzza/NVForever/pull/6483), [#6485](https://github.com/LootJunkieAzza/NVForever/pull/6485), [#6486](https://github.com/LootJunkieAzza/NVForever/pull/6486)의 병합 및 공식 빌드 검증 이후 확정합니다.

지원되는 빌드에서는 UTF-8 플러그인 인코딩을 선택하고, 지원되는 경우 한국어 UI 및 글꼴을 엔진 설정에서 따로 선택하세요. 기존 한국어 빌드의 설정 예시는 다음과 같습니다.

```ini
[Text]
CodePage=65001

[Settings]
language=ko
```

공식 엔진의 옵션과 글꼴 동작은 실제 배포 버전의 문서를 따릅니다. MO2를 사용한다면 NVForever를 MO2에서 실행하고, 번역된 ESM은 원래 파일 이름을 유지합니다.

[패쳐 사용법과 빌드](../tools/esm-ko/README.md) · [Linux](korean-linux.md)
