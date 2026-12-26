# nbrowser-public

[NBrowser 공개 사이트](https://wayne-kim.github.io/nbrowser-public/)와 [오늘의 발견](https://wayne-kim.github.io/nbrowser-public/discover/)을 관리합니다.

## 스토어 등록 주소

| 용도 | URL |
| --- | --- |
| 앱 소개 및 마케팅 | https://wayne-kim.github.io/nbrowser-public/ |
| 앱 및 Chrome 확장 지원 | https://wayne-kim.github.io/nbrowser-public/support.html |
| 앱 개인정보 처리방침 | https://wayne-kim.github.io/nbrowser-public/privacy.html |
| Chrome 확장 개인정보 처리방침 | https://wayne-kim.github.io/nbrowser-public/chrome-privacy.html |

## 배포와 호환성

- `main`에 올린 정적 파일은 GitHub Pages로 배포됩니다. 매일 한국 시각 07시 17분에 실행하도록 설정한 작업이 [발견 피드](https://wayne-kim.github.io/nbrowser-public/feeds/v1/latest.json)를 갱신합니다.
- 앱은 NBrowser 저장소의 `src/domain/publicSite.json`에서 기본 주소와 예비 주소를 읽습니다. 앱 저장소에서 `npm run check:public-links`와 `npm run check:public-links -- --alternate`로 두 경로를 확인합니다.
- 이전 앱과 이미 제출한 스토어 정보는 `/nbrowser-legal/`에 접근할 수 있습니다. 이 경로는 `Wayne-Kim/Wayne-Kim.github.io`의 `docs/nbrowser-legal/`에서 제공합니다. 피드 경로는 구버전도 읽을 수 있는 v1 JSON을 직접 반환해야 합니다. 기존 Git 저장소 링크의 리다이렉트를 유지하기 위해 이전 이름의 저장소를 다시 만들지 않습니다.
