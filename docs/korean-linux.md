# Linux 한국어 패치

Linux x86_64용 패키지입니다. Ubuntu 24.04에서 빌드하며 glibc 2.39 이상이 필요합니다.
Windows 설치기와 같은 UI를 사용합니다. Python을 별도로 설치할 필요는 없습니다.

## 설치

1. 공식 **NVForever 0.9.0 Linux x86_64** 배포본을 압축 해제합니다.
2. `NVForeverKoreanPatcher-linux-x86_64.tar.gz`를 압축 해제합니다.
3. 일반 사용자 계정으로 `NVForeverKoreanPatcher`를 실행합니다. 터미널에서는 `./NVForeverKoreanPatcher`를 사용합니다.
4. `3. NVForever 런처·UI 한국어`를 선택합니다.
5. `nvforever`와 `nvforever-launcher`가 있는 설치 폴더를 지정하고 적용합니다.
6. 기존 `nvforever-launcher`에서 실행합니다.

Steam Deck에서는 데스크톱 모드에서 설치합니다. Steam Deck 실물 검증 여부는 해당 릴리즈 설명을 확인하세요.
원본 NVForever의 그래픽 드라이버·Vulkan 등 실행 요구사항도 충족해야 합니다.
Ubuntu의 X11 실행에는 `libxkbcommon-x11-0`, OpenGL에는 `libegl1 libgl1`도 필요합니다.

설정 폴더는 `NVFOREVER_HOME` 환경 변수를 우선하며, 없으면
`$XDG_DATA_HOME/nvforever` 또는 `~/.local/share/nvforever`를 사용합니다.
게임 폴더는 Steam과 Flatpak Steam의 기본 라이브러리 및 `libraryfolders.vdf`에서 찾습니다.
찾지 못해도 폴더 찾기로 직접 선택할 수 있습니다.

이미 한국어 ESM을 사용한다면 3번만 적용하세요. 영문 원본의 번역이 필요한 경우에만
1번(New Vegas) 또는 2번(TTW)을 선택합니다. TTW를 게임 Data 폴더에 설치했다면 2번만 선택합니다.
원본 ESM·ESP·BSA는 패키지에 포함하지 않습니다.

설정에는 `[Text] CodePage=65001`, `[Settings] language=ko`를 지정합니다.
이미 설정한 게임 경로·그래픽·음량·키 설정은 보존합니다.

## 업데이트·복원

기존 0.9.0 한국어 패치 위에 3번을 다시 적용할 수 있습니다.
이전 기록이 복사된 다른 설치 폴더의 것이거나 현재 파일과 다르다면 이전 백업을
`nvf-korean-backup-previous-*`에 보존하고 현재 파일을 새로 백업합니다.
이 경우 복원은 이번 적용 직전 상태로 돌아갑니다.
설정 변경은 보존하며 네이티브 실행 파일의 실행 권한도 유지합니다.

복원은 선택한 항목에만 적용합니다. ESM·TTW 백업은 `esm-ko-backup`,
엔진·런처·설정 백업은 `nvf-korean-backup`에 있습니다.

## 글꼴

Linux 패키지에는 Pretendard Regular 1.3.9와 Noto Sans CJK KR Regular 2.004를 포함합니다.
Pretendard를 우선하고 한자·일본어·조합 자모 등 부족한 글리프에는 Noto CJK를 사용합니다.
설치기 글꼴 등록은 해당 프로세스에만 적용하며 시스템 글꼴 설정은 변경하지 않습니다.
기존 CJK 렌더러를 사용하며 외부 `CjkFontPath`를 지정할 수도 있습니다.

두 글꼴은 원본 바이트를 유지하며 SIL Open Font License 1.1로 배포합니다.
라이선스는 패키지와 설치 폴더의 `fonts/OFL.txt`, `fonts/Noto-OFL.txt`에 있습니다.

- [Pretendard 1.3.9 원본](https://github.com/orioncactus/pretendard/tree/v1.3.9/packages/pretendard/dist)
  - `cjk-fallback.otf` SHA-256 `3ffbacde6ab8411f1d2db54bb9b1f0b3ee2a738932033722cf0388c06aed1c93`
- [Noto Sans CJK 2.004 원본](https://github.com/notofonts/noto-cjk/tree/Sans2.004)
  - `cjk-universal.otf` SHA-256 `6bcb2a0703aa137e874fc2dffa85f6c21ba9a67fa329e81b8c801663af7e992a`

## 빌드

엔진과 런처는 공식 release 워크플로와 같이 Ubuntu 24.04의 Rust stable에서
각 워크스페이스의 `cargo build --release --locked`로 빌드합니다.
배포 설치기는 실행 코드가 같은 상태로 디버그 정보만 분리합니다. 필요하면 별도 debug 심벌 압축의
`nvforever.debug`, `nvforever-launcher.debug`를 해당 실행 파일 옆에 놓습니다.
빌드 후 `objcopy --only-keep-debug`, `objcopy --strip-debug`, `objcopy --add-gnu-debuglink`를 사용합니다.

일반적인 Linux 빌드 의존성은 `libasound2-dev libudev-dev libwayland-dev libxkbcommon-dev`입니다.
설치기는 Python 3.12, `python3-tk`, PyInstaller 6.20.0을 사용합니다.

`tools/esm-ko/build_package.py`에 공통 번역표·사전과 Linux 엔진·런처를 전달합니다.
`--out package-linux --font <Pretendard.otf> --font-license <OFL.txt>`와
`--fallback-font <NotoSansCJKkr-Regular.otf> --fallback-license <LICENSE>`를 함께 지정합니다.
출력 폴더는 입력 자료와 분리해야 합니다.

`NVF_PATCHER_PACKAGE`를 해당 패키지 폴더의 절대 경로로 지정한 뒤
`python -m PyInstaller --noconfirm tools/esm-ko/patcher.spec`로 네이티브 설치기를 만듭니다.
Linux 설치기는 Linux에서, Windows 설치기는 Windows에서 빌드합니다.
