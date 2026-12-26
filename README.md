# nbrowser-public

[NBrowser 공개 사이트](https://wayne-kim.github.io/nbrowser-public/)와 [오늘의 발견](https://wayne-kim.github.io/nbrowser-public/discover/)을 관리합니다.

## 스토어 등록 주소

| 용도 | URL |
| --- | --- |
| 앱 소개 및 마케팅 | https://wayne-kim.github.io/nbrowser-public/ |
| 앱 및 Chrome 확장 지원 | https://wayne-kim.github.io/nbrowser-public/support.html |
| 앱 개인정보 처리방침 | https://wayne-kim.github.io/nbrowser-public/privacy.html |
| Chrome 확장 개인정보 처리방침 | https://wayne-kim.github.io/nbrowser-public/chrome-privacy.html |

## 언어별 발견

한국어 원문은 `feeds/v1/latest.json`, 영어 원문은 `latest.en.json`에 발행합니다. 다른 언어도 `latest.<언어>.json`을 사용합니다. 중국어는 `zh-Hans`와 `zh-Hant`, 세르비아어는 `sr`와 `sr-Latn`으로 분리합니다. 각 문자 표기를 원문에서 바로 읽을 수 있도록 위키백과의 `zh-hans`·`zh-hant`와 `sr-ec`·`sr-el` 경로를 연결합니다. 앱은 선택한 언어를, 웹은 주소의 `?lang=ko` 같은 선택값과 브라우저 언어 순서를 따릅니다. 웹의 주제 이름과 언어 선택 목록은 `discover/languages.json`에 있습니다.

- `scripts/sources.py`에서 언어별 주제, 발행처, RSS 주소와 허용한 원문 호스트를 관리합니다. 한국어·영어판은 9개 주제마다 최대 12건을 발행합니다. 제목과 원문 페이지의 언어를 확인합니다. 수집에 실패하면 해당 판의 기존 글을 유지합니다.
- 정기 기사가 모든 주제를 채우지 못하는 언어는 해당 언어의 위키백과에서 읽을거리를 먼저 고릅니다. 원문 주소는 Wikidata의 언어별 문서 연결과 MediaWiki의 문서 정보를 대조하고 동음이의어·누락 문서를 제외합니다. 날짜가 없는 문서는 `publishedAt: null`입니다. 여기에 확인한 발행처의 기사를 주제별로 최대 3건씩 추가합니다.
- 읽을거리 사진은 원문에 있는 파일 중 Wikimedia Commons에서 원본과 이용 조건을 확인한 사진을 사용합니다. 새 사진을 넣을 때는 `feeds/v1/credits.json`에도 원본·저작자·라이선스와 링크를 추가합니다. [사진 출처](https://wayne-kim.github.io/nbrowser-public/discover/credits.html)에서 확인할 수 있습니다.

## 게시물별 미리보기

피드를 만들 때 원문의 `og:image`를 먼저 확인하고, 적합한 사진이 없으면 본문에서 찾습니다. 여러 글에 반복되는 대표 이미지와 작은 아이콘, 광고, 프로필 사진 등은 걸러냅니다. 선택한 이미지는 긴 변이 최대 720px인 JPEG로 `feeds/v1/previews/`에 저장합니다. 앱과 웹은 피드의 `preview.file`로 사진을 읽습니다. 이미지를 표시할 수 없는 글은 제목과 출처만으로도 열 수 있습니다.

원문 사진이 없는 기술 해설처럼 그림이 이해를 돕는 글에는 내용을 확인한 AI 삽화를 등록할 수 있습니다. 경기 일정이나 실제 인물·사건을 오해하게 만들 수 있는 글은 그림 없이 둡니다. 한 삽화는 한 글에만 사용합니다. 나중에 원문 사진을 찾으면 사진이 우선합니다.

발행 작업은 새 피드에 연결된 JPEG를 모두 열어 파일명과 내용, 크기, 중복 여부를 확인합니다. 목록에서 빠진 원문 사진은 새 피드를 저장한 뒤 정리하며, 등록한 삽화는 보관합니다.

Python 3.14 환경에서 아래 명령으로 기존 게시물과 RSS 확인 시각을 유지하며 이미지를 갱신할 수 있습니다.

```sh
python3 -m pip install -r scripts/requirements.txt
python3 -m unittest discover -s scripts
python3 scripts/publish_feed.py --previews-only
```

삽화를 추가할 때는 `python3 scripts/publish_feed.py --language en --illustration "원문 URL" "삽화.png"`를 사용합니다. 언어와 현재 공개된 원문 URL이 정확히 일치해야 합니다. `scripts/illustrations.json`, 해당 언어의 `feeds/v1/latest*.json`, `feeds/v1/previews/`의 변경을 함께 확인합니다. 앱과 웹은 `preview.source`가 `generated`인 이미지에 ‘AI 삽화’를 표시합니다.

## 배포와 호환성

- `main`에 올린 정적 파일은 GitHub Pages로 배포됩니다. 매일 한국 시각 07시 17분에 실행하도록 설정한 작업이 [발견 피드](https://wayne-kim.github.io/nbrowser-public/feeds/v1/latest.json)를 갱신합니다.
- NBrowser 앱은 `src/domain/publicSite.json`에 지정한 저장소에서 피드를 읽습니다. GitHub Pages 요청에 실패하면 같은 저장소의 [main 원본](https://raw.githubusercontent.com/Wayne-Kim/nbrowser-public/main/feeds/v1/latest.json)을 확인합니다.
- 앱 저장소에서 `npm run check:public-links`로 두 피드와 홈·지원·개인정보·발견 페이지를 검사합니다. iOS 심사 전에는 `npm run check:public-links -- --app-store`로 모든 지역의 실제 등록 정보와 승인 후 자동 출시 설정도 확인합니다.
- iOS 0.5.0(42)와 5.1.0(43)이 참조하는 `/nbrowser-legal/`에는 2026년 12월 26일의 사본이 남아 있습니다. 이 사본은 `Wayne-Kim/Wayne-Kim.github.io`의 `docs/nbrowser-legal/`에서 제공합니다. 일일 피드 갱신은 이 저장소에서만 진행합니다. GitHub의 기존 저장소 주소가 계속 연결되도록 이전 이름을 다시 사용하지 않습니다.
