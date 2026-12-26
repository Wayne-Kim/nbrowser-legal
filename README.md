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
- NBrowser 앱은 `src/domain/publicSite.json`에 지정한 저장소에서 피드를 읽습니다. GitHub Pages 요청에 실패하면 같은 저장소의 [main 원본](https://raw.githubusercontent.com/Wayne-Kim/nbrowser-public/main/feeds/v1/latest.json)을 확인합니다.
- 앱 저장소에서 `npm run check:public-links`로 두 피드와 홈·지원·개인정보·발견 페이지를 검사합니다. iOS 심사 전에는 `npm run check:public-links -- --app-store`로 모든 지역의 실제 등록 정보와 승인 후 자동 출시 설정도 확인합니다.
- iOS 0.5.0(42)와 5.1.0(43)이 참조하는 `/nbrowser-legal/`에는 2026년 12월 26일의 사본이 남아 있습니다. 이 사본은 `Wayne-Kim/Wayne-Kim.github.io`의 `docs/nbrowser-legal/`에서 제공합니다. 일일 피드 갱신은 이 저장소에서만 진행합니다. GitHub의 기존 저장소 주소가 계속 연결되도록 이전 이름을 다시 사용하지 않습니다.
