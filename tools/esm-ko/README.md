# NVForever 한국어 패쳐 / Fallout 3 · New Vegas ESM 한글 패쳐

## 패쳐 (`NVForeverKoreanPatcher.exe`)

3번은 공식 NVForever 0.9.0 배포본을 먼저 설치해야 합니다. 게임과 런처를 끄고 실행한 뒤, 필요한 항목만 골라 `적용`을 누릅니다. 각 항목은 따로 `복원`할 수 있습니다.

| 항목 | 고르는 폴더 | 하는 일 |
|---|---|---|
| 1. New Vegas ESM 번역 | New Vegas 게임 폴더 | Steam 영문 원본 `FalloutNV.esm`과 DLC에 번역 적용 |
| 2. TTW 번역 | TTW 설치 결과 폴더 (`TaleOfTwoWastelands.esm`이 있는 곳) | TTW가 만든 Fallout 3·New Vegas ESM 전부에 번역 적용 |
| 3. NVForever 런처·UI 한국어 | NVForever 폴더, 설정 폴더 | 한국어 지원 실행 파일·`lang/ko.toml` 설치, `NVForever.ini`에 `CodePage=65001`, `language=ko` |

- 바꾸는 파일은 먼저 같은 폴더 안 `esm-ko-backup`(3번은 `nvf-korean-backup`)에 복사합니다.
- TTW를 게임 `Data` 폴더에 설치했다면 2번만 고르세요. 2번이 New Vegas ESM도 함께 번역합니다.
- TTW 설치기를 다시 돌리기 전에는 2번을 복원하세요. 설치기는 영문 원본 ESM을 확인합니다.
- 기존 0.9.0 한국어 패치는 3번을 다시 적용하면 자동으로 업데이트합니다. 먼저 수동 복원할 필요가 없습니다.
- 게임이 추가한 키 설정과 사용자가 바꾼 그래픽·음량 등은 업데이트와 복원 시 보존합니다. 수정된 설정 파일을 복원할 때는 패치가 지정한 두 값만 원래 값으로 되돌립니다. 사용자가 별도로 고른 값은 유지합니다.
- 3번 실행 파일은 한국어 지원이 들어간 이 저장소의 0.9.0 빌드입니다. 다른 버전에는 적용하지 않습니다.
- 공식 업데이트·폴더 복사·수동 수정으로 이전 설치 기록과 달라졌다면 이전 백업을 `nvf-korean-backup-previous-*`에 보존하고 현재 0.9.0 파일을 새로 백업하여 적용합니다. 이 경우 복원은 이번 적용 직전 상태로 돌아갑니다.
- 수동 복원 시 바뀐 실행 파일이나 손상된 백업을 발견하면 덮어쓰지 않고 중단합니다. 설정 파일이 달라졌다는 이유로 복원을 막지는 않습니다.

번역 자료: 한국어 ESM 번역과 xTranslator 사전(TTW·YUP)은 한국어 번역자들의 작업이며 수정·재배포가 허용된 자료입니다.
번역 표에 없던 화면 문장 70개는 이 패쳐의 보충 번역입니다.

패쳐 만들기: `build_package.py`로 `package/`를 만든 뒤 `python -m PyInstaller patcher.spec`.
빌드 환경에는 `pyinstaller`와 EXE 아이콘 변환용 `pillow`가 필요합니다. 설치기 실행에는 별도 Python 설치가 필요하지 않습니다.

Linux 네이티브 설치·경로·폰트·빌드 방법은 [Linux 안내](../../docs/korean-linux.md)를 참고하세요.

## 명령줄 도구 (`esm_ko.py`)

한국어로 번역된 ESM과 영문 원본 ESM을 비교해 **번역된 문자열만** 번역 표로 뽑고,
그 표를 다른 사람의 영문 원본 ESM에 적용합니다. 번역 ESM 파일 자체를 배포하지 않아도 됩니다.
Python 3.11 이상이 필요합니다.

## 번역 표 만들기 (번역 배포자)

한국어 ESM 폴더와, 같은 파일 이름의 영문 원본 ESM 폴더를 준비합니다.

```powershell
python esm_ko.py extract --korean D:\Korean-ESM-backup\FalloutNV --english "C:\...\Fallout New Vegas\Data" --out tables\FalloutNV
```

플러그인마다 `<이름>.json`이 생깁니다. 문자열은 FormID, 레코드 종류, 필드 종류와 순번으로 찾습니다.
영문과 같은 문자열(미번역)과, 번역 과정에서 비텍스트 구조가 바뀐 레코드는 넣지 않습니다.

## 적용 (사용자)

게임을 끄고 실행합니다.

```powershell
python esm_ko.py apply --data "C:\...\Fallout New Vegas\Data" --tables tables\FalloutNV
```

- 바꾸기 전 원본을 대상 폴더 안의 `esm-ko-backup`에 복사합니다.
- 파일 수정 시각을 원본과 같게 둬서 로드 순서가 바뀌지 않습니다.
- 영문 원본 버전이 다르면 경고를 띄우고, 구조가 맞는 레코드만 적용합니다.
- 오류가 나면 바꾼 파일을 바로 되돌립니다.

NVForever에서는 `NVForever.ini`에 `[Text] CodePage=65001`이 필요합니다(docs/korean.md).

## 되돌리기

```powershell
python esm_ko.py restore --data "C:\...\Fallout New Vegas\Data"
```

패치 뒤에 다른 프로그램이 ESM을 바꿨다면 멈춥니다. 그래도 되돌리려면 `--force`를 붙입니다.

## TTW, Fallout34 등 설치기

이 설치기들은 영문 원본 ESM을 확인합니다. **먼저 restore로 원본을 되돌린 뒤** 설치기를 실행하고,
끝나면 다시 apply 하세요.

### TTW 결과물 번역

TTW는 Fallout 3 ESM을 New Vegas 형식으로 바꾸면서 FormID 앞자리와 레코드 구조를 바꿉니다.
`apply-ttw`는 레코드를 **원래 파일과 ID**로 찾고, 지금 문장이 번역 표를 만든 **영문 원문과 같을 때만**
바꿉니다. TTW가 고친 문장이나 새로 넣은 문장은 xTranslator 사전(`.sst`)에서 같은 레코드·필드·영문을 찾아 채웁니다.

```powershell
python esm_ko.py apply-ttw --data D:\TTW --tables tables\Fallout3 tables\FalloutNV --sst "F:\...\UserDictionaries\FalloutNV\taleoftwowastelands_en_ko.sst" "F:\...\UserDictionaries\FalloutNV\yupttw_en_ko.sst"
```

문장은 비교 전에 맞춥니다: UTF-8/Windows-1252, 굽은 따옴표·대시·말줄임표, 공백과 줄바꿈,
TTW 변환에서 `�`로 깨진 아포스트로피. 그래도 남은 문장은 같은 레코드 종류·필드에서 **같은 영문의
번역이 하나뿐일 때** 그 번역을 씁니다(번역 표가 사전보다 먼저). 영문을 그대로 둔 "번역"(공백만 다르거나,
8단어 이상인데 한글이 없는 문장)은 번역으로 치지 않고 다음 출처로 넘어갑니다.

### 보충 번역 (`--extra`)

번역 표와 사전에 없는 문장은 보충 번역 파일로 채웁니다. `apply`와 `apply-ttw` 모두 받습니다.

```json
{"format": 1, "lines": [
  {"record": "DIAL", "field": "TDUM", "en": "Me buy things.", "ko": "나 물건 사."}
]}
```

레코드 종류·필드·영문(위와 같은 방식으로 맞춤)이 같은 곳에 적용합니다. 다른 출처가 없을 때만 씁니다.

TTW 3.x 결과물 사본에서 측정한 한국어 비율입니다.

| 파일 | 번역 표만 | + TTW 사전 | + 문장 맞춤·보충 번역 |
|---|---|---|---|
| Fallout3.esm | 96.2% | 96.4% | 96.7% |
| TaleOfTwoWastelands.esm | 76.8% | 95.1% | 95.8% |
| YUPTTW.esm | 79.0% | 97.4% | 97.6% |
| DLC 5개 | 92.8–96.7% | 92.9–96.9% | 93.2–96.9% |

남은 영문은 대부분 화면에 나오지 않는 문자열(내부 대화 주제 이름, 퀘스트 로그 메모, 음악 세트 이름),
터미널 암호·코드, 원래 영문으로 두는 고유명사(ED-E, FIDO, G.E.C.K.)와 탄약 약칭입니다.

## 지원 범위

이름 FULL, 설명 DESC, 퀘스트 일지·목표, 대사, 터미널, 메시지 버튼, 진영 계급, 탄약 약칭,
무기 VATS 이름, 지역 지도 이름, 텍스트 NOTE, 문자열 GMST, 신체 부위 이름(VATS), 능력치 약칭,
활성화 문구(New Vegas). 스크립트 안의 문자열과 음성은 다루지 않습니다.

## 검증 결과

한국어 ESM에서 번역 표를 만든 뒤 Steam 영문 원본에 적용하고, 결과를 한국어 ESM과 다시 비교했습니다.

| 게임 | 플러그인 | 적용한 문자열 | 한국어 ESM과 다른 문자열 | 적용 못 한 레코드 |
|---|---|---|---|---|
| New Vegas | 본편 + DLC 9개 | 86,974 | 0 | 0 |
| Fallout 3 | 본편 + DLC 5개 | 63,288 | 0 | 0 |

결과 파일은 한국어 ESM보다 0.1~3% 큽니다. 압축 레코드를 다시 압축하는 수준이 다르고,
월드맵 캐시(`WRLD` `OFST`)를 영문 원본 그대로 두기 때문입니다. 문자열은 같습니다.

## 테스트

```powershell
python -m unittest -v test_esm_ko
```

번역 표(`tables/`)에는 번역자의 번역문이 들어 있으므로 저장소에 커밋하지 않습니다.
