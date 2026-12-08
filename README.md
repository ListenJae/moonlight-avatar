# Moonlight Avatar — Mac

달빛탐정 Live2D 웹 데모와 iPhone 얼굴 추적. 개인별 표정 보정, 반응 강도 조절, 아바타 확대/복귀를 포함합니다.

## Mac 실행

```sh
git clone https://github.com/ListenJae/moonlight-avatar.git
cd moonlight-avatar
```

1. Python 3.11을 설치합니다. Homebrew 사용 시 `brew install python@3.11`.
2. 저장소 폴더에서 `bash setup-mac.sh`를 실행합니다.
3. https://www.live2d.com/en/sdk/download/web/ 에서 Cubism SDK for Web의 약관을 확인하고 다운로드합니다. Core의 `live2dcubismcore.min.js`를 `web/vendor/live2dcubismcore-5.3.min.js`로 복사합니다. 기존 Windows 작업본의 동일 파일을 개인 맥으로 옮겨도 됩니다. Core는 공개 저장소에 올리지 마세요.
4. `bash start-mac.sh` 실행 후 http://127.0.0.1:8760/static/demo.html 을 엽니다.
5. iPhone과 Mac을 같은 Wi-Fi에 연결합니다. http://127.0.0.1:8760/ 에 표시되는 새 Mac의 HTTPS 주소/QR로 iPhone 페이지를 열고 카메라를 시작합니다. 이전 Windows IP는 사용하지 않습니다. 로컬 인증서 안내는 직접 확인하고 카메라 권한을 허용하세요.

Mac 내장 카메라: `bash start-mac.sh webcam`. macOS 개인정보 보호 설정에서 실행 터미널의 카메라 권한이 필요합니다. 카메라 없이 점검: `bash start-mac.sh simulator`. 종료: Ctrl+C.

개인 표정 보정은 브라우저 저장소에 있으므로 GitHub에는 포함되지 않습니다. Mac에서 새 체험자 보정을 진행하세요. 인증서와 장치 인증 토큰도 새 기기에서 생성됩니다. 이 서버는 신뢰하는 로컬 네트워크에서 사용하며 인터넷 포트 포워딩은 하지 마세요.

## 개발

### Cubism/PSD 원본 편집

`editable/`에 최신 **v13 CMO3**, **v21 파츠 PSD**, **v13 표정 PSD**가 들어 있습니다. Mac에서도 Cubism Editor로 CMO3를 열어 리깅을 이어가고, PSD는 원화 편집에 사용합니다. 자세한 파일 설명과 웹 재내보내기는 [원본 편집 안내](editable/README.md)를 참고하세요.

`src/`에 TypeScript와 Cubism Web Framework 소스가 있습니다. npm의 esbuild로 각각 번들링합니다:

```sh
npm install --no-save esbuild@0.25.12
npx esbuild src/moonlight-rig.ts --bundle --format=iife --target=es2020 --outfile=web/moonlight-rig.js
npx esbuild src/calibration-ui.ts --bundle --format=iife --target=es2020 --outfile=web/calibration.js
```

## 배포 및 검증 범위

Windows 실행본은 그대로 보존하고 별도로 이식했습니다. macOS 카메라 백엔드와 상대경로를 수정했습니다. 실제 Mac 카메라/브라우저 실행은 아직 검증하지 않았습니다.

Live2D Core는 별도 공식 SDK입니다: https://docs.live2d.com/en/cubism-sdk-manual/cubism-core/ . 포함된 Framework/셰이더의 라이선스는 `src/CubismWebFramework-5-r.5/LICENSE.md`를 따릅니다. 모델 이미지의 공개는 별도 재사용 라이선스 부여를 의미하지 않습니다.

현재 표정 원화 전환은 웹 렌더러에서 처리합니다. 모델만 VTube Studio로 옮기면 동일한 표정 전환이 보장되지 않습니다. 기존 눈 감기/시선 조합의 메시 문제는 이 이식에서 수정하지 않았습니다.
