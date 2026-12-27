<p align="center">
  <img src=".github/assets/logo.png" width="120" alt="minibt desk logo">
</p>

<h1 align="center">minibt desk</h1>

<p align="center"><b>시장 데이터, 리서치, 전략, 거래를 모두 내 컴퓨터에.</b></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-1f1f1f?style=flat-square" alt="License: Apache-2.0"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20x64-1f1f1f?style=flat-square" alt="Platform: Windows x64">
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-1f1f1f?style=flat-square" alt="Python 3.12 | 3.13">
  <a href="https://github.com/MiniBtMaster/minibt/releases"><img src="https://img.shields.io/github/v/release/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Latest release"></a>
  <a href="https://github.com/MiniBtMaster/minibt/stargazers"><img src="https://img.shields.io/github/stars/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Stars"></a>
  <img src="https://img.shields.io/badge/free-open%20source-f36b21?style=flat-square" alt="Free and open source">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <b>한국어</b> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**내 컴퓨터에서 실행되고, UI부터 툴체인까지 열려 있는 로컬 퀀트 워크스페이스.**

시장 데이터, 차트, 백테스트, 스트래티지 랩, 감사 가능한 AI Agent가 하나의 데스크톱에 모여 있습니다. 데이터, 전략, 레이아웃, 로그는 내 컴퓨터에 남고 계정과 키는 직접 관리합니다. 무료 오픈 소스이며, 오프라인에서도 로컬 워크스페이스를 온전히 열 수 있습니다.

<p align="center"><img src="docs/assets/desk-home.png" alt="minibt desk 오프라인 워크스페이스"></p>

> 스크린샷: `minibt desk --offline` (v1.4.1, Windows, 내장 `l2609_60` 샘플 데이터).
> 내장 CSV(`sample_btc_daily`, `sample_eth_daily`, `sample_spy_daily` 및 선물 샘플)는 모두 **합성 데모 데이터**이며 실제 시장 데이터가 아닙니다.

## 오픈 설계

minibt desk는 하나의 거대한 폐쇄형 앱이 아니라 로컬 우선 플랫폼과 역할이 명확히 나뉜 모듈의 집합입니다.

- **로컬 우선, 클라우드 종속 없음.** 시장 캐시, 레이아웃, 전략, 로그, 모의 계좌가 모두 내 컴퓨터에 저장됩니다. `--offline`은 시장 데이터 계정 없이도 로컬 차트와 샘플 데이터를 열 수 있습니다.
- **안과 밖이 같은 계약을 사용.** 데이터 소스, 지표, 전략은 공개 계약과 `PluginManifest`를 통해 연결되며, 내장 기능과 서드파티 확장이 같은 탐색·활성화·검증 절차를 사용합니다.
- **사람과 AI가 같은 동작을 사용.** UI에서 할 수 있는 일은 PI 어시스턴트, MCP, CLI에서도 같은 명령/도구 테이블로 수행할 수 있습니다. 모든 도구 호출은 카드로 기록되며, 위험 작업과 실거래 주문은 권한 확인이 필요합니다.
- **리서치부터 거래까지 한 벌의 전략 코드.** 지표, 백테스트, 리플레이, 모의 거래, 지원되는 실거래가 같은 Python 전략을 공유합니다. 백테스트 결과는 재현용 매니페스트와 공유 리포트로 내보낼 수 있습니다.
- **마법은 없고 모두 확인 가능.** 데이터 출처, 지연 여부, 갭 수, 피드 상태, AI가 변경한 단계가 모두 UI에 출처와 상태와 함께 표시됩니다.

<p align="center"><img src="docs/assets/desk-slideshow.gif" alt="minibt desk 기능 슬라이드쇼"></p>

## 핵심 모듈

**시장 및 시세: 시세, 스크리너, 히트맵, 관심 목록.** 여러 시장을 하나의 시세 페이지에서 다룹니다.
- 시장 분류는 전체, 선물, 주식, 암호화폐, 글로벌을 포함하며 유형/거래소 필터, 검색, 가상 스크롤 시세 표, sparkline, 하단 티커 제공
- 관심 목록 및 그룹, 시세 보드, 상승/이변/범위 알림, 주식 스크리너, 히트맵 및 드릴다운, 경제 캘린더와 뉴스, 종목 상세
- 다양한 시세 피드: TQSDK(톈친), CTP / XTP 카운터, Futu OpenD, Binance / Bybit / OKX, Yahoo 지연 글로벌 시세, Swissquote 실시간 FX, MT5, IB
- 시세 피드 상태 머신: 상태 패널, 실패 백오프, 로딩 중지/재연결, 연결 끊김 일시정지 안내와 복구 후 보충 갱신. 데이터 품질(합성/로컬/실시간/지연/과거), 갭 및 마지막 바 오래됨 안내
- 로컬 데이터: CSV, Parquet, TDX 로컬 데이터, 시세 녹화. 가져온 파일에 지표, 전략, 백테스트를 적용 가능

<p align="center"><img src="docs/assets/desk-quote1.png" alt="minibt desk 시세 목록"></p>
<p align="center"><img src="docs/assets/desk-quote2.png" alt="minibt desk 시장 히트맵"></p>

**차트: TradingView 스타일의 Python 네이티브 차트.**
- 멀티 차트 레이아웃: 1 / 2 / 3 / 4 / 6 / 9 화면 프리셋. 각 셀마다 종목/주기/지표를 따로 설정하며 레이아웃 저장, 가져오기, 내보내기 가능
- 20가지 차트 유형: 바, 캔들, 빈 캔들, 블랙골드 캔들, 거래량 캔들, 라인, 스텝 라인, 영역, HLC 영역, 베이스라인, 컬럼, 하이-로우, 평균 캔들, Renko, Kagi, P&F, Line Break, Range, Footprint
- 지표는 Python: Pandas-TA, TA-Lib, TradingView, Tulip, FinTA, BtInd, TqTa, TqFunc, Factors, Pair, Alpha101 / Alpha191 등 라이브러리 내장. 사용자 정의 `BtIndicator`, 파라미터 저장, 메인/서브 페인, 공유 서브 페인 지원
- 그리기와 알림: 추세선, 수평선, 채널, 피보나치, 패턴, 화살표, 텍스트 도구 및 도구 상자. 가격/지표선/지표 신호/그리기 조건 알림, 다중 조건 조합, 쿨다운 중복 방지, 소리/데스크톱/Ops 알림
- 차트 세부 기능: 2단계 시세, DOM, 거래량 프로파일, 종목 비교, 시간대 전환, 휴장 갭 압축, 바 단위 리플레이, 멀티 타임프레임 전략 자동 분할. 오른쪽 사이드바에 관심 목록, 알림, 개체 트리, 데이터 품질, PI 세션 통합

<p align="center"><img src="docs/assets/desk-chart.png" alt="minibt desk 차트 페이지"></p>

**퀀트 리서치 및 백테스트: 아이디어에서 재현 가능한 결과까지.**
- 간결한 전략 API: 약 20줄로 완성 전략 작성. `Bt().run()`은 기본적으로 pylightcharts 네이티브 창을 사용하고 Bokeh 및 브라우저 모드도 지원
- 이중 백테스트 엔진: 바 단위 전략 백테스트 + Cython 신호 레벨 고속 백테스트. 자산 곡선, 낙폭, 거래 내역, 손절/익절, 다중 전략 비교
- 파라미터 최적화: 그리드 서치, Optuna 베이지안 최적화, 단목표/다목표/가중치. 최적화 진행 상황과 시행 표는 스트래티지 랩에서 확인
- 리서치 워크벤치: `minibt.lab`은 팩터 평가, walk-forward, Sharpe / PSR / DSR / PBO, bootstrap, 실험 대장, 수용 기준을 제공
- 전략 편집기: LSP(자동 완성/호버/이동/진단), 중단점 디버깅, 핫 리로드, 초안 복구, 기록 스냅샷, 템플릿과 코드 조각, 분할 화면, 읽기 전용 오버레이
- 결과 출력: 재현 가능한 manifest(`minibt repro show / verify`), 자체 포함 HTML 공유 리포트, CSV / JSON 내보내기

<p align="center"><img src="docs/assets/desk-lap.png" alt="minibt desk 스트래티지 랩"></p>

**AI Agent: PI 어시스턴트, MCP, CLI가 감사 가능한 도구를 공유.**
- 앱 내 PI 어시스턴트: 독립 PI 워크스페이스, 차트 오른쪽 사이드바 PI 세션 페이지, 플로팅 버튼. 도구 카드에 Agent가 호출한 desk 명령을 표시하며 다중 세션, 분기/재생성, 컨텍스트 압축, 비용/사용량 표시 지원
- 외부 연결: stdio MCP 서버(`python -m minibt.desk.mcp`), HTTP / CLI 스크립트 진입점(`python -m minibt.desk.cli`), VS Code 확장 `minibt-charts`
- 권한과 감사: 위험 도구 확인 카드, 실거래 주문 이중 확인, 리스크 감사 필드, 감사 로그 `~/.minibt/ai/audit.jsonl`. 모델과 API 키 설정은 내 컴퓨터에 유지
- 모델 설정: PI에서 원하는 모델 공급자를 연결합니다. Agent는 숨겨진 동작이 아니라 명시적 도구를 통해 현재 차트/백테스트 컨텍스트를 읽습니다

<p align="center"><img src="docs/assets/desk-pi.png" alt="minibt desk PI 어시스턴트"></p>

**거래, 계좌 및 시세 피드: 기본은 모의 거래, 실거래는 명시적 확인.**
- 계좌 및 거래: 계좌 개요 카드, 포지션/주문/체결/미체결 주문, 주문/청산/취소/반대매매/전체 취소, 모의 계좌와 다중 계좌 전환(페이지/차트 셀 단위 격리)
- 연결 채널: TQSDK 선물(콰이치 모의/실거래), CTP / XTP 선물 카운터, Futu OpenD 주식과 모의 거래, 로컬 모의 계좌. 암호화폐는 현재 읽기 전용 시세
- 리플레이 및 시뮬레이션: 바 단위 리플레이, 로컬 모의 체결과 대장, 전략 실거래 멀티프로세스 실행 및 중지
- 보안 경계: 로컬 우선, 기본적으로 `127.0.0.1`에만 바인딩. API 토큰, MCP 도구 범위, 실거래 확인 설정 가능. 계정 자격 증명과 서드파티 시장 데이터는 설치 프로그램에 포함하지 않음

<p align="center"><img src="docs/assets/desk-chart-pi.png" alt="minibt desk 차트와 PI 어시스턴트"></p>

**개발자 및 확장: 데이터, 지표, 전략을 재사용 가능한 플러그인으로.**
- 플러그인 시스템: `PluginManifest`, `PluginRegistry`, 데스크톱 플러그인 관리 페이지. 어댑터, 전략, 지표 등을 지원하며 내장 플러그인과 서드파티 플러그인이 같은 인덱스 내보내기/검증/인증 흐름을 사용
- 기여 템플릿: `contrib/templates/`에 데이터 어댑터, 전략, 지표 템플릿과 합성 fixtures 제공. 제출 전 `python scripts/check_plugin_templates.py` 실행
- 확장 지점: Python 지표/전략, MCP 도구, 명령 테이블, 모듈 SDK, VS Code 확장. 공개 계약에는 `BacktestResult`, `DataCatalog`, `ChartModel`, `PluginManifest` 등이 포함
- 로컬 개발자 도구: `minibt doctor` 환경 점검, `minibt bench` 성능 벤치마크, `minibt plugins` 플러그인 인덱스, `python -m minibt desk.headless` 헤드리스 서비스

## 커뮤니티 및 확장

커뮤니티가 기여한 데이터 어댑터, 전략, 지표는 공식과 같은 공개 계약을 사용하며 플러그인 시스템에서 활성화하고 검증할 수 있습니다.

- 기여 템플릿 및 리뷰 체크리스트: [`contrib/README.md`](contrib/README.md) · [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md)
- 플러그인 템플릿 설명: [`docs/en/plugin-templates.md`](docs/en/plugin-templates.md)
- 행동 강령: [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · 보안: [`SECURITY.md`](SECURITY.md)
- 기여 가이드: [`CONTRIBUTING.md`](CONTRIBUTING.md)

## 사용 가이드

minibt desk가 처음인가요? 먼저 오프라인 워크스페이스를 실행한 뒤 상황에 맞는 5분 가이드를 선택하세요:

- 문서 인덱스: [`docs/en/README.md`](docs/en/README.md) · 전체 중국어 문서: [minibt.cn](https://www.minibt.cn)
- 중국어 가이드: [minibt 백테스트 프레임워크 가이드](docs/zh/backtest-framework.md) · [버전 업데이트 하이라이트](docs/zh/release-highlights.md) · [VS Code 확장 minibt-charts](docs/zh/minibt-charts.md)
- 5분 시작하기: [백테스트](docs/en/quickstart-backtest.md) · [CSV / Parquet](docs/en/quickstart-csv.md) · [MCP / Agent](docs/en/quickstart-mcp.md) · [Docker / 헤드리스](docs/en/quickstart-docker.md)
- 주제별 튜토리얼: [로컬 CSV 차트와 백테스트](docs/en/tutorial-csv-desk.md) · [암호화폐 읽기 전용 시세](docs/en/tutorial-crypto.md) · [미국 / 홍콩 주식](docs/en/tutorial-us-stocks.md)
- 데모 및 프로토타입: [60초 데모 스크립트](docs/en/demo-60s.md) · [브라우저 Playground](docs/en/playground/index.html) · [공유 리포트 예시](docs/en/report-example.html)
- 릴리스 및 검증: [글로벌 프리뷰 안내](docs/en/global-preview.md) · [벤치마크](docs/en/benchmark.md) · [릴리스 체크리스트](docs/RELEASE_CHECKLIST.md) · [기계 판독 요약](docs/en/llms.txt)

## 빠른 시작

[Releases](https://github.com/MiniBtMaster/minibt/releases)에서 Windows 설치 프로그램을 다운로드해 실행하거나 소스 / PyPI에서 시작하세요:

```bash
pip install minibt
minibt desk --offline          # 데스크톱 창(Qt)
# 또는: minibt desk --offline --browser   # 브라우저 셸
```

국내 선물(톈친 / 콰이치 모의)에 연결할 때는 계정을 전달하거나 로그인 창에서 직접 로그인합니다:

```bash
minibt desk --user 계정 --password 비밀번호
minibt desk --user 계정 --password 비밀번호 --no-stocks
minibt desk --futu-host 127.0.0.1 --futu-port 11111   # 주식: 로컬 FutuOpenD
```

**현재 플랫폼 지원:**

| 경로 | 상태 |
|---|---|
| Windows x64 데스크톱 설치 프로그램 | 사용 가능(**서명 안 됨**, SmartScreen 경고 가능) |
| `pip install minibt` + `minibt desk` | Windows에서 사용 가능. macOS / Linux의 Qt 창은 Qt / WebEngine 환경에 따라 다름 |
| 브라우저 셸 / 헤드리스 서비스 | `minibt desk --browser`, `python -m minibt.desk.headless` |
| Docker / 셀프 호스팅 | 로컬 `Dockerfile` / `docker-compose.yml` 사용 가능(이미지 게시는 아직 미완료) |
| 브라우저 Playground | 로컬 정적 프로토타입(`docs/en/playground/index.html`), 호스팅 버전 미출시 |
| 영어 UI | Beta: `Settings → language`(설정의 인터페이스 언어). 소스 언어는 여전히 중국어 우선 |

> 자세한 플랫폼 매트릭스와 알려진 제한은 [`docs/en/global-preview.md`](docs/en/global-preview.md)를 참고하세요.
> 개발 및 로컬 점검: `python minibt/scripts/check_all.py`, `pytest -q`. 전체 패키징과 릴리스 절차는 [`RELEASING.md`](RELEASING.md)와 [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md)를 참고하세요.

## 데이터 출처

minibt desk는 **서드파티 시장 데이터를 포함하지 않습니다**. 데이터는 사용자가 로컬에 설정한 피드, 게이트웨이, 로컬 파일에서 가져오며 수집된 데이터는 로컬에 저장되고 이후 읽기는 로컬 캐시를 우선합니다.

- **국내 선물:** TQSDK 톈친(콰이치 모의 / 실거래), CTP / XTP 선물 카운터. TQSDK 계정 또는 증권사 / 모의 카운터와 해당 런타임이 필요합니다.
- **주식:** Futu OpenAPI(로컬 FutuOpenD, 기본 `127.0.0.1:11111`), 홍콩 / 미국 주식 등 Futu가 지원하는 시장을 지원합니다.
- **암호화폐:** Binance, Bybit, OKX의 공개 시세 API(현재 읽기 전용 시세).
- **글로벌 및 실시간 데이터:** Yahoo 지연 시세(글로벌 지수 / FX / 원자재 / 미국 국채 수익률 / 암호화폐), Swissquote 실시간 FX / 귀금속, MetaTrader 5, Interactive Brokers(로컬에 설정된 게이트웨이 / 터미널 기능에 따라 다름).
- **로컬 및 오프라인:** CSV, Parquet, TDX 로컬 데이터(`.day` / `.lc5` / `.lc1`), 시세 녹화. 샘플 CSV는 모두 합성 데이터입니다.

각 업스트림에는 자체 이용 약관이 있습니다. 데이터를 연결, 저장, 내보내기, 재배포하기 전에 적절한 권한이 있는지 확인하세요. 데이터 소스 컴플라이언스 목록과 주의 사항은 [`DATA_SOURCES.md`](DATA_SOURCES.md)를 참고하세요.

## 알려진 제한

- Python **3.12 / 3.13**용 wheel을 배포합니다. 3.14 코드는 대응했지만 업스트림 의존성의 cp314 wheel은 아직 준비되지 않았습니다.
- 데스크톱 설치 프로그램은 현재 **Windows x64**만 지원하며 **서명되지 않았습니다**. 오프라인 검증은 실제 증권사 / 거래소에 연결하지 않으며, 실거래는 자신의 환경에서 안내에 따라 확인하고 테스트해야 합니다.
- 내장 샘플 데이터는 합성 데이터이며 실제 시장 데이터가 아닙니다. 브라우저 Playground와 샘플 리포트는 로컬 정적 프로토타입입니다. 데스크톱 차트 페이지와 스트래티지 랩은 **자체 포함 정적 HTML 공유 리포트** 내보내기를 지원하지만 호스팅 게시는 아직 구현되지 않았습니다(hosted report publishing is not implemented).
- 영어 UI는 Beta(`Settings → language`)이며 소스 문자열은 여전히 중국어 중심입니다. 데모 영상 / 5분 튜토리얼의 스토리보드와 자막 초안은 로컬의 [`docs/en/demo-60s.md`](docs/en/demo-60s.md) 등 문서에 있으며, 최종 녹화, 나레이션, 업로드는 수동 절차입니다.
- 백테스트는 과거 시뮬레이션이며 **미래 수익을 보장하지 않습니다**. 이 프로젝트는 투자 조언이 아닙니다. 거래는 기본적으로 모의 계좌를 사용하며 실거래 주문에는 명시적 확인이 필요합니다.
- 서드파티 전략, 스크립트, 플러그인은 사용자 권한으로 실행됩니다. 실행 전에 코드를 직접 검토하세요.

## 로드맵

거래 및 실거래 실행 확장 · 커뮤니티 플러그인과 템플릿 생태계 · 호스팅 공유 리포트 / 온라인 Playground · 서명된 설치 프로그램과 더 넓은 플랫폼 검증.

## 프로젝트 후원

minibt desk가 도움이 된다면:

- Star를 눌러 더 많은 사람이 이 로컬 퀀트 워크스페이스를 찾을 수 있게 해 주세요;
- [GitHub Issues](https://github.com/MiniBtMaster/minibt/issues)에서 문제나 요청을 남겨 주세요(중국어/영어 환영);
- [`CONTRIBUTING.md`](CONTRIBUTING.md) / [`contrib/README.md`](contrib/README.md)를 통해 데이터 소스, 지표, 전략, 문서 기여를 제출해 주세요;
- [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md)와 [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md)의 커뮤니티 리뷰에 참여해 주세요.

## 라이선스 및 감사의 글

minibt / minibt desk는 [Apache-2.0](LICENSE) 라이선스입니다. TradingView Lightweight Charts™(Apache-2.0), pylightcharts, lightweight-charts-python(MIT)을 비롯한 많은 오픈 소스 프로젝트 위에 만들어졌습니다. 전체 크레딧과 이전 MIT 라이선스 고지는 [NOTICE](NOTICE)를 참고하세요.

minibt desk는 투자 조언이 아닙니다.
