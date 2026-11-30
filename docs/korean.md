# 한국어로 플레이하기

NVForever는 별도 설치기 없이 한국어 메뉴와 한국어 게임 텍스트를 표시합니다.
릴리스 ZIP에 `lang/ko.toml`이 들어 있으므로 설정 세 줄만 추가하면 됩니다.

## 1. 설정

NVForever 홈 폴더(기본: `문서\My Games\NVForever`)의 `NVForever.ini`에 추가합니다.
런처 오른쪽 위의 `폴더 열기`로 열 수 있습니다.

```ini
[Text]
CodePage=65001

[Settings]
language=ko
```

- `CodePage=65001`: 플러그인(ESM/ESP)의 텍스트를 UTF-8로 읽습니다. 한국어 번역 ESM은 UTF-8로
  저장되어 있습니다. 영문 원본 문자열이 섞여 있어도 그대로 표시됩니다.
- `language=ko`: NVForever 자체 메뉴, Pip-Boy 라벨, 알림, 런처를 한국어로 표시합니다.
  게임 안 설정 메뉴나 런처 설정에서 `한국어`를 골라도 같습니다.

한글 글꼴은 Windows의 맑은 고딕을 자동으로 사용합니다. 다른 글꼴을 쓰려면 절대 경로로 지정합니다.

```ini
[Interface]
CjkFontPath=C:\Fonts\Pretendard-Bold.ttf
```

## 2. 번역 ESM

NVForever는 게임 파일을 바꾸지 않고, 원래 게임이 읽는 플러그인을 그대로 읽습니다.
이미 원본 게임을 한국어로 플레이하고 있다면 추가 작업이 없습니다.

- 번역 ESM을 게임 `Data` 폴더에 넣었다면: 그대로 읽습니다.
- Mod Organizer 2를 쓴다면: MO2에서 NVForever를 실행하거나 `--mo2`를 사용합니다
  ([mod-organizer-2.md](mod-organizer-2.md)).

번역 ESM은 원본과 같은 파일 이름(`FalloutNV.esm`, `DeadMoney.esm` 등)을 유지해야 합니다.
tNVSE용 DLL, 사전 파일, 글꼴 설정은 원본 게임 렌더러용이므로 NVForever에는 필요하지 않습니다.

## 3. 문서 폴더에 쓸 수 없을 때

Windows의 `제어된 폴더 액세스`가 문서 폴더를 막으면 설정과 세이브를 저장하지 못합니다.
NVForever를 허용 목록에 추가하거나, `NVFOREVER_HOME` 환경 변수로 다른 홈 폴더를 지정합니다.

```powershell
[Environment]::SetEnvironmentVariable("NVFOREVER_HOME", "D:\NVForever-home", "User")
```

## 번역 추가·수정

메뉴 번역은 `lang/ko.toml`에 있습니다. 형식은 [lang/README.md](../lang/README.md)를 참고하세요.
