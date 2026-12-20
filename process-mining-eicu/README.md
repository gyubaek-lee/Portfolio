# 중환자실 감염 환자 치료 경로 프로세스 마이닝

- 수업: 프로세스마이닝 개인 프로젝트 (2026)
- 데이터: eICU Collaborative Research Database Demo v2.0.1 (PhysioNet)
- 내용: patient, diagnosis, treatment 표를 결합해 감염 환자 591명의 이벤트 로그를 만들고, Heuristic Miner, Genetic Miner, Token-based Replay를 외부 라이브러리 없이 구현

## 결과
| 모델 | arc 수 | fitness |
| --- | ---: | ---: |
| Heuristic Miner (임계값 0.6) | 87 | 0.934 |
| Genetic Miner (60세대) | 51 | 0.926 |

## 실행
1. PhysioNet에서 eICU Demo의 `patient.csv.gz`, `diagnosis.csv.gz`, `treatment.csv.gz`를 받아 코드와 같은 폴더에 둔다.
2. `python eicu_pm.py` (Python 3, 추가 설치 없음)
3. 이벤트 로그 CSV와 그림(SVG)이 같은 폴더에 저장된다.
