# Fallout 3 · New Vegas ESM 한글 패쳐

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

- 바꾸기 전 원본을 게임 폴더의 `esm-ko-backup`에 복사합니다.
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
