# Linux ESM 한글 패쳐

v0.1.0-beta.1 준비 브랜치의 패쳐는 New Vegas와 TTW ESM만 변경합니다. Linux용 NVForever 엔진·런처·폰트·설정은 배포하지 않습니다.

## 사용
1. 게임을 종료합니다.
2. 빌드된 Linux 패쳐를 일반 사용자로 실행합니다. Steam Deck에서는 데스크톱 모드를 사용합니다.
3. New Vegas 게임 폴더 또는 TTW 결과 폴더를 선택하여 적용합니다. TTW가 게임 Data 폴더에 있으면 TTW만 선택합니다.
4. UTF-8/CP65001 및 한글 표시를 지원하는 NVForever를 별도로 설치하고 설정합니다.

Steam·Flatpak Steam과 추가 라이브러리 경로를 탐색하며 직접 지정할 수도 있습니다. 패쳐의 한글 UI에는 시스템에 설치된 한국어 글꼴이 필요합니다. 원본 데이터 백업은 esm-ko-backup에 보존합니다. 기존 엔진 복원은 이전 패쳐를 이용하세요.

## 빌드
Linux에서는 Python 3.11 이상, Tk, PyInstaller 및 Pillow가 필요합니다. tools/esm-ko에서 기존 번역 데이터로 build_package.py를 실행한 뒤 python -m unittest -v 및 python -m PyInstaller patcher.spec를 실행합니다. Windows 설치기는 Windows에서, Linux 설치기는 Linux에서 빌드하고 각 산출물의 --check 및 SHA-256을 검증합니다.

이 브랜치의 Linux 빌드 및 Steam Deck 실기 테스트는 아직 완료되지 않았습니다.
