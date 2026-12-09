# 유성구 안심·모범 식당 지도 — Firebase Hosting

`public/index.html` 한 장짜리 정적 지도(Leaflet)입니다. Firebase Hosting에 올리면
`https://<프로젝트ID>.web.app` 주소로 누구나 볼 수 있습니다.

## 자동 배포 (GitHub Actions)

이 저장소의 Settings → Secrets and variables → Actions 에 두 값을 넣으면
`yuseong-map/` 이 바뀌어 push 될 때마다(또는 Actions 탭에서 수동 실행) 자동 배포됩니다.

| Secret | 값 |
| --- | --- |
| `FIREBASE_PROJECT_ID` | Firebase 프로젝트 ID (예: `yuseong-food-map`) |
| `FIREBASE_SERVICE_ACCOUNT` | 서비스 계정 JSON 키 전체 내용 |

서비스 계정 키: Firebase 콘솔 → 프로젝트 설정 → 서비스 계정 → "새 비공개 키 생성".
(또는 로컬에서 `firebase init hosting:github` 를 실행하면 키 생성과 Secret 등록을 자동으로 해 줍니다.)

## 수동 배포

```bash
npm i -g firebase-tools
firebase login
cd yuseong-map
firebase deploy --only hosting --project <프로젝트ID>
```
