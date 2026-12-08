# Mac에서 원본 편집

- `moonlight-detective-prototype-v13-expressions.cmo3`: 현재 웹 모델의 Cubism 편집 원본. 이 파일을 Mac용 Cubism Editor에서 열어 리깅을 이어갑니다.
- `moonlight-detective-rig-source-v21-coat-split.psd`: 몸체·머리·의상 등의 최신 파츠 원화. 코트 앞/안감 분리를 포함합니다.
- `moonlight-isolated-expressions-v13.psd`: 추가한 눈 12종·입 12종·홍조 1종, 총 25개 표정 레이어.

PSD는 원화 수정용입니다. 기존 리깅을 이어갈 때는 PSD로 새 모델을 만드는 대신 CMO3부터 여세요. PSD 수정 후 기존 모델에 교체/재가져오기 작업을 합니다. Windows의 PSD 위치를 묻는 경우 이 폴더의 해당 PSD를 지정하세요. Mac에서 실제 파일 열기 및 재연결은 아직 확인하지 않았습니다.

CMO3에는 원화와 부모 연결, 선택 파라미터가 포함되어 있지만 25개 표정의 표시 전환은 웹 코드에서 처리합니다. Cubism 자체의 표정 불투명도 키 전체가 완성된 것으로 간주하지 마세요. 기본 눈 감기+시선 조합의 기존 메시 결함도 남아 있습니다.

수정 후 웹에 적용할 때는 별도 CMO3로 저장하고 런타임 파일(MOC3, model3.json, physics3.json, cdi3.json, 텍스처)을 `web/models/moonlight-v13/`에 내보냅니다. 현재 웹 코드는 파라미터/ArtMesh ID로 원화를 찾으므로 ID를 바꾸면 `src/expression-layers.ts` 등의 연결도 수정해야 합니다.

원본은 재저장하거나 변환하지 않고 그대로 복사했습니다. `checksums.json`에 원본과 동일함을 확인한 SHA-256을 기록했습니다.
