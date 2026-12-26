# 답치기 · KMLE 이론 자료

[답치기에서 이론 읽기](https://shinmg33.github.io/dapchigi/theory.html)

KMLE-dictionary에서 분리한 필기 20과목의 이론과 그 안에서 사용하는 표·이미지를 담습니다. KMLE 문제·기출 해설 및 CPX/OSCE 실기 자료는 포함하지 않습니다. 원래 비공개 저장소의 설정은 변경하지 않았습니다.

저장소 소유자는 2026-12-03 이 자료의 공개 재배포 허락을 받았다고 확인했습니다. 원문의 내용과 참고 문헌을 보존하며, 내용의 권리는 각 원저작자에게 있습니다. 이 저장소가 추가적인 재사용 허락을 부여하는 것은 아닙니다.

이곳은 답치기의 이론 파일 제공용 저장소입니다. 읽기 화면·검색·단원 목차·기출 해설 링크는 [답치기](https://github.com/shinmg33/dapchigi)에서 관리합니다. 별도로 배포하여 기존 앱의 배포 용량 한도를 유지합니다.

`library.json`은 파일별 해시를 제공합니다. 이론 HTML의 실행 코드와 위험한 주소는 가져오는 단계에서 제거하며, 이론 간 링크는 답치기 페이지로 연결합니다. `media/`에는 실제 이론 본문에서 참조하는 파일만 포함합니다.

## 내용정리 갱신

SCH 저장소에서 `python tools/update_kmle.py --source <설치 ZIP 또는 데이터 폴더> --library <이 저장소 경로>`를 실행한다. 승인된 필기 이론의 변경 결과와 연결 정보를 검증한 뒤, 이 저장소의 변경을 먼저 배포한다. 이론 저장소에 해당 판이 올라온 것을 확인한 뒤 SCH 목차와 오프라인 버전을 배포한다. [SCH 갱신 절차](https://github.com/shinmg33/dapchigi/blob/main/docs/kmle-theory.md)

`python tools/package_library.py`는 현재 내용과 이전 설치에 필요한 본문·그림을 검증해 `_site/`를 만든다. 공개 대상은 배포 목록에 실린 파일로 한정한다. 원문 SHA와 단원 연결 근거는 SCH의 `content/kmle-provenance.json`과 `content/kmle-link-review.json`에 있다.
