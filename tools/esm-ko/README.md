# Fallout 3NT Korean ESM Patcher

## v0.1 — 게임 데이터 전용 프리릴리즈

Fallout 3, Fallout: New Vegas, Tale of Two Wastelands의 ESM 번역을 UTF-8로 적용합니다.
엔진, 런처, UI, 폰트, INI는 수정하지 않습니다. Fallout 4는 지원하지 않습니다.

| 항목 | 고르는 폴더 | 적용 범위 |
|---|---|---|
| New Vegas | 게임 폴더 | 원본 본편 및 DLC 9개 + NVForever용 GMST JSON |
| Fallout 3 | 게임 폴더 | 원본 본편 및 DLC 5개 |
| TTW | TaleOfTwoWastelands.esm이 있는 폴더 | TTW 변환본, 본편·DLC, TTW·YUPTTW |

- 원본 게임 번역과 TTW 번역은 서로 다른 레코드 매칭 방식으로 적용합니다.
- 기존 UTF-8 한글을 보존하고, TTW에 남은 식별 가능한 CP949 및 정확히 확인된 깨짐 패턴은 UTF-8로 복구합니다. 불확실한 문자열은 임의로 덮어쓰지 않습니다.
- 원본 게임 백업은 esm-ko-backup, TTW 적용 직전 사본은 esm-ko-backup-ttw에 보존합니다. 이전 버전의 TTW 백업은 이전 버전으로 복원하세요.
- TTW 변환본에는 원본 게임 번역을 적용하지 마세요. TTW 설치기는 원본 ESM을 요구할 수 있으므로 영문 원본으로 설치한 후 TTW 번역을 적용하는 방법을 권장합니다. 이미 한글화된 변환 결과물은 별도로 처리하지만 실제 TTW 설치기 자체의 호환을 보장하지 않습니다.
- 모든 새 번역은 UTF-8입니다. NVForever의 UTF-8 및 한국어 렌더링 지원 또는 이에 상응하는 게임 실행 환경이 필요합니다. Fallout 3 원본 엔진의 UTF-8 인게임 표시는 미검증입니다.
- 번역 표·사전은 이전 배포본의 자료를 재사용합니다. 원본 ESM·ESP·BSA는 포함하지 않습니다.
- 정식 한국어 지원 NVForever가 배포되고 호환성을 확인한 이후 v1.0을 계획합니다.

### GMST 동시 설치 (v0.1 개발 후보)
New Vegas ESM 번역 선택 시 검증된 UTF-8 `Data/Strings/FalloutNV.esm.GMST.json`을 함께 설치합니다.
NVForever의 NVSD 지원을 이용하며 추가 ESP나 실행 파일은 설치하지 않습니다. Fallout 3와 TTW에는 이번 단계에서 적용하지 않습니다.
원본 마스터와 FormID/EDID를 대조한 후 ESM과 같은 백업 기록에 새 JSON을 기록합니다.
다른 JSON이 이미 있으면 덮어쓰지 않고 적용을 중단하며, 동일한 기존 파일은 소유하지 않습니다.
복원은 패처가 생성한 변경되지 않은 JSON만 삭제하며 이후 수정된 JSON은 보존합니다.
기존 v0.1의 ESM 패치가 남아 있으면 먼저 해당 버전으로 복원하세요.

포르투갈어 NVSD의 원본 대응표와 권한이 확인된 한국어 GMST 플러그인을 준비한 뒤
`nvsd_gmst.py --reference <FalloutNV.esm.GMST.json> --korean-plugin <한국어 ESP> --english-master <영문 FalloutNV.esm> --out <새 출력 폴더>`
를 실행하고 gmst-audit.json의 미매칭·해시·충돌을 검토하세요. 실제 데이터와 영문 서식 인수 검증이 끝나기 전에는 배포하지 않습니다.
번역 데이터 자체는 Git에 커밋하지 않습니다.

v0.1 후보 입력은 `gmst-v0.1-manifest.json`에 고정합니다: 1,315개, 승인된 SHA-256, 충돌로 제외한 `sAccept`와 `sLevelUpSkillCounterPl` 2개. `python verify_release_gmst.py <GMST JSON>`으로 확인할 수 있습니다. 빌드 시 동일 SHA-256이 필요하며 실제 설치 시 대상 FalloutNV.esm의 레코드 충돌을 검사합니다. 원작 전체 및 인게임 검증이 완료된 것으로 간주하지 않습니다.

패처 빌드: 기존 배포용 자료와 검증한 GMST JSON을 저장소 밖에서 준비하세요.
```powershell
python build_package.py --tables <tables> --sst <ttw.sst> <yupttw.sst> --extra <supplement.json> --gmst <verified FalloutNV.esm.GMST.json>
python -m unittest -v
python -m PyInstaller patcher.spec
```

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

설치기 자체는 영문 원본 ESM을 요구할 수 있습니다. 영문으로 복원한 뒤 TTW를 설치하고 apply-ttw를 사용하는 방법을 권장합니다. 이미 한글화된 TTW 변환 결과물은 기존 번역을 보존하며 적용합니다. TTW 복원은 restore --ttw를 사용하세요.

### TTW 결과물 번역

TTW는 Fallout 3 ESM을 New Vegas 형식으로 바꾸면서 FormID 앞자리와 레코드 구조를 바꿉니다.
`apply-ttw`는 레코드를 **원래 파일과 ID**로 찾고, 지금 문장이 번역 표를 만든 **영문 원문과 같을 때만**
바꿉니다. 이미 한글이면 보존하고 식별 가능한 기존 CP949는 UTF-8로 변환합니다. TTW가 고친 문장이나 새로 넣은 문장은 xTranslator 사전(`.sst`)에서 같은 레코드·필드·영문을 찾아 채웁니다.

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

## 기존 버전 검증 기록

한국어 ESM에서 번역 표를 만든 뒤 Steam 영문 원본에 적용하고, 결과를 한국어 ESM과 다시 비교했습니다.

| 게임 | 플러그인 | 적용한 문자열 | 한국어 ESM과 다른 문자열 | 적용 못 한 레코드 |
|---|---|---|---|---|
| New Vegas | 본편 + DLC 9개 | 86,974 | 0 | 0 |
| Fallout 3 | 본편 + DLC 5개 | 63,288 | 0 | 0 |

결과 파일은 한국어 ESM보다 0.1~3% 큽니다. 압축 레코드를 다시 압축하는 수준이 다르고,
월드맵 캐시(`WRLD` `OFST`)를 영문 원본 그대로 두기 때문입니다. 문자열은 같습니다.

## v0.1 로컬 검증

보관 중인 영문 원본 Fallout 3 ESM 6개와 해당 번역 표로 UTF-8 적용, 재적용, 원본 복원 해시를 검사했습니다. 적용 문자열 63,242개, 구조 불일치 0, 누락 레코드 0입니다. TTW ESM 3개 사본(Anchorage, TaleOfTwoWastelands, YUPTTW)의 적용 및 별도 백업·복원도 통과했습니다. 단위 테스트: Windows 24개 통과(4개 Linux 전용 제외), WSL Linux 28개 통과. 실제 한글화된 원본을 사용하는 TTW 설치기 실행 및 게임 내 표시 검증은 미실시입니다.

## 테스트

```powershell
python -m unittest -v test_esm_ko
```

번역 표(`tables/`)에는 번역자의 번역문이 들어 있으므로 저장소에 커밋하지 않습니다.
