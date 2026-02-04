# Django Server Skeleton

이 폴더는 Django 프로젝트에 업로드 엔드포인트를 붙이기 위한 최소 app 코드입니다.

## 포함 파일
- serverapp/views.py : /api/upload/segment/ 업로드 처리
- serverapp/urls.py  : URL 라우팅
- settings_media_snippet.py : MEDIA_ROOT/MEDIA_URL 설정 스니펫

## 적용 방법(요약)
1) Django 프로젝트에 `serverapp` 폴더를 복사
2) settings.py `INSTALLED_APPS`에 'serverapp' 추가
3) 프로젝트 urls.py에 include 추가
4) MEDIA 설정 추가 후 runserver

업로드는 form-data로 받습니다:
- file: mp4
- device_id
- created_ts
- last_light_state
- is_stop
