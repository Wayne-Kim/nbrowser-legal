# nbrowser-public

NBrowser의 [발견 피드](feeds/v1/latest.json), [발견 페이지](discover/), [지원](support.html), [앱 개인정보 처리방침](privacy.html), [Chrome 개인정보 처리방침](chrome-privacy.html)을 관리합니다.

Orca의 프로젝트 이름은 `nbrowser-public`이고 현재 GitHub Pages 경로는 `/nbrowser-legal/`입니다. 프로젝트 표시 이름만 바꾸면 공개 주소는 그대로 유지됩니다.

## 공개 주소를 옮길 때

1. NBrowser 앱 저장소의 `src/domain/publicSite.json`에서 운영 주소를 `primary`, 이전할 주소를 `alternate`에 둡니다. 두 주소 모두 끝에 `/`가 필요합니다.
2. 새 경로에 같은 파일을 게시한 뒤 앱 저장소에서 `npm run check:public-links -- --alternate`로 피드와 네 페이지를 검사합니다. 피드 요청에는 HTML 안내 페이지 대신 v1 JSON을 반환해야 합니다.
3. 새 주소가 정상일 때 두 주소의 우선순위를 바꿉니다. Chrome 웹 스토어 소개문과 앱 스토어의 개인정보 처리방침·지원·마케팅 URL도 함께 확인합니다. `npm run check:public-links`는 운영 주소와 로컬에 있는 등록 자료를 검사합니다. 스토어에 등록된 값은 별도로 확인합니다.
4. 기존 앱과 이미 배포한 링크를 위해 이전 경로에서도 최신 피드와 지원·개인정보 페이지를 계속 제공합니다. 새 버전의 재시도 기능은 이미 설치된 구버전에 적용되지 않습니다.
