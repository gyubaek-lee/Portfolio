# 중환자실 감염 환자 치료 경로의 프로세스 마이닝
# 데이터: eICU Collaborative Research Database Demo (v2.0.1)
# 구현: Heuristic Miner, Genetic Miner, Token-based Replay
 
 
# 기본 설정
# 필요한 라이브러리를 불러오고, 모든 경로 앞뒤에 붙일 인공 시작·끝 활동(START, END)과
# 데이터 파일을 찾을 폴더를 정합니다.
import os, csv, gzip, random, math, statistics, webbrowser
from collections import Counter, defaultdict
from pathlib import Path
from html import escape
 
START, END = "▶START", "■END"    # 인공 시작·끝 활동 (입실·퇴실 활동이 여러 개라 하나로 모음)
BASE = os.path.dirname(os.path.abspath(__file__))   # 이 코드가 있는 폴더 (데이터 파일도 같은 폴더에 둠)
 
 
 
 
# 감염 판정과 활동 변환 규칙
 
# INFECTION_PATTERN: 감염 환자를 고르는 기준 단어 (진단명에 하나라도 있으면 감염 환자)
INFECTION_PATTERN = "sepsis|septic|infectious diseases|pneumonia|urinary tract infection|cellulitis"
 
 
 
 
# admit_group, discharge_group: 원본의 입실 경로와 퇴실 결과를 각각 4개 활동으로 묶음
# (퇴실은 사망 여부를 가장 먼저 판단)
def admit_group(src):
    src = str(src)
    if src == "Emergency Department": return "Admit from ED"
    if src in ("Floor", "Acute Care/Floor", "Step-Down Unit (SDU)"): return "Admit from Ward"
    if src in ("Operating Room", "Recovery Room", "PACU"): return "Admit from OR"
    return "Admit from Other"
 
def discharge_group(loc, status):
    if status == "Expired" or loc == "Death": return "Death in ICU"
    if loc in ("Floor", "Acute Care/Floor", "Step-Down Unit (SDU)", "Telemetry"): return "Discharge to Ward"
    if loc == "Home": return "Discharge Home"
    return "Transfer Out"
 
 
 
 
# TREATMENT_RULES: 치료명을 9개 치료 활동으로 바꾸는 규칙
# (치료명에 왼쪽 문자열이 포함되면 오른쪽 활동으로 바꾸며, 위에서부터 처음 맞는 규칙을 적용)
TREATMENT_RULES = [
    ("infectious diseases|cultures", "Culture Taken"),
    ("therapeutic antibacterials", "Antibiotics"),
    ("medications|antibacterials", "Antibiotics"),
    ("medications|antibiotics", "Antibiotics"),
    ("mechanical ventilation", "Mechanical Ventilation"),
    ("endotracheal tube|insertion", "Mechanical Ventilation"),
    ("oxygen therapy", "Oxygen/NIV"), ("non-invasive ventilation", "Oxygen/NIV"), ("CPAP/PEEP", "Oxygen/NIV"),
    ("|vasopressors", "Vasopressors"), ("inotropic agent", "Vasopressors"),
    ("blood product administration", "Transfusion"),
    ("normal saline administration", "IV Fluids"), ("Lactated Ringer", "IV Fluids"),
    ("colloid administration", "IV Fluids"),
    ("renal|dialysis", "Dialysis"),
    ("chest x-ray", "Imaging"), ("CT scan", "Imaging"),
]
 
# TIE_ORDER: 같은 시각에 기록된 치료의 정렬 순서 (검사 → 초기 처치 → 집중 치료)
TIE_ORDER = {a: i for i, a in enumerate(["Culture Taken", "Imaging", "IV Fluids", "Antibiotics",
             "Oxygen/NIV", "Mechanical Ventilation", "Vasopressors", "Transfusion", "Dialysis"])}
 
 
# map_treatment: 규칙을 실제로 적용하는 함수 (맞는 규칙이 없으면 None → 로그에서 제외)
def map_treatment(s):
    for pat, act in TREATMENT_RULES:
        if pat in s:
            return act
    return None
 
 
# 파일 읽기와 시간 변환 도우미
# read_csv_gz: 압축 CSV 읽기 / to_int: 문자열을 숫자로 바꾸기
# clock_to_min: 입실 시각을 분으로 바꾸기 / fmt_time: 분을 'Day N 시:분'으로 바꾸기 (Day 1 = 각 환자의 입실일)
def read_csv_gz(name):
    with gzip.open(os.path.join(BASE, name), "rt", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))
 
def to_int(x):
    return int(float(x)) if x not in ("", None) else None
 
def clock_to_min(hms):
    h, m = hms.split(":")[:2]
    return int(h) * 60 + int(m)
 
def fmt_time(t):
    return f"Day {t // 1440 + 1} {t % 1440 // 60:02d}:{t % 60:02d}"
 
 
# 이벤트 로그 만들기
# patient, diagnosis, treatment 세 표를 체류 번호(patientunitstayid)로 결합해 이벤트 로그를 만듦
def build_event_log(tie_order=None, save=True):
    tie_order = tie_order or TIE_ORDER
    patients = read_csv_gz("patient.csv.gz")
    diags = read_csv_gz("diagnosis.csv.gz")
    treats = read_csv_gz("treatment.csv.gz")
    print(f"원본: 중환자실 체류 {len(patients)}건, 진단 {len(diags)}행, 치료 {len(treats)}행")
    # diagnosis 표: 감염 진단이 있는 체류 번호만 고름
    pats = INFECTION_PATTERN.lower().split("|")
    inf = {r["patientunitstayid"] for r in diags if any(w in r["diagnosisstring"].lower() for w in pats)}
    print(f"감염 진단이 있는 체류 = {len(inf)}건")
    # treatment 표: 치료를 활동으로 바꾸고, 같은 치료는 처음 기록된 시각만 남김
    first = defaultdict(dict)
    for r in treats:
        act = map_treatment(r["treatmentstring"])
        if act is None:
            continue
        t = to_int(r["treatmentoffset"])
        sid = r["patientunitstayid"]
        if act not in first[sid] or t < first[sid][act]:
            first[sid][act] = t
    # patient 표: 감염 환자만 골라 Case ID 1~591번을 붙이고 입실·치료·퇴실 이벤트를 합침
    rows, id_map = [], []
    cohort = sorted((r for r in patients if r["patientunitstayid"] in inf), key=lambda r: int(r["patientunitstayid"]))
    for cid, r in enumerate(cohort, 1):
        sid = r["patientunitstayid"]
        id_map.append((cid, sid))
        admit = clock_to_min(r["unitadmittime24"])
        ev = first.get(sid, {})
        t_min = min(ev.values()) if ev else 0
        t_max = max(ev.values()) if ev else 0
        # 입실은 모든 치료보다 1분 앞, 퇴실은 모든 치료보다 1분 뒤에 둠
        # (세 번째 값은 같은 시각일 때의 정렬 순서: 입실 -1, 치료 0~8, 퇴실 99)
        case = [(admit_group(r["unitadmitsource"]), min(0, t_min) - 1, -1)]
        case += [(act, t, tie_order[act]) for act, t in ev.items()]
        case.append((discharge_group(r["unitdischargelocation"], r["unitdischargestatus"]),
                     max(to_int(r["unitdischargeoffset"]), t_max) + 1, 99))
        case.sort(key=lambda e: (e[1], e[2]))
        rows += [(cid, act, admit + t) for act, t, _ in case]   # timestamp = 입실 시각 + 경과 분
    rows.sort(key=lambda x: (x[2], x[0]))
    # 이벤트 로그 CSV와 Case ID ↔ 원본 체류 번호 대응표를 저장
    if save:
        with open(os.path.join(BASE, "event_log_infection_icu.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Case ID", "Activity", "Timestamp"])
            w.writerows((cid, act, fmt_time(t)) for cid, act, t in rows)
        with open(os.path.join(BASE, "case_id_map.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Case ID", "patientunitstayid"])
            w.writerows(id_map)
    return rows
 
# 로그 정리와 탐색
# traces_of: 이벤트를 환자별로 모으기
def traces_of(log):
    tr = defaultdict(list)
    for cid, act, t in log:
        tr[cid].append((act, t))
    return dict(sorted(tr.items()))
 
# tie_rate: 연속된 치료 중 같은 시각에 기록된 쌍이 얼마나 되는지 세기
def tie_rate(log):
    pairs = ties = 0
    for evs in traces_of(log).values():
        ts = [t for a, t in evs if not a.startswith(("Admit", "Discharge", "Death", "Transfer"))]
        pairs += max(len(ts) - 1, 0)
        ties += sum(x == y for x, y in zip(ts, ts[1:]))
    return ties, pairs
 
# get_variants: 활동 순서가 같은 환자를 variant로 묶기
def get_variants(log):
    return Counter(tuple(a for a, _ in evs) for evs in traces_of(log).values())
 
# add_start_end: 모든 variant 앞뒤에 START, END를 붙이기
def add_start_end(variants):
    return Counter({(START,) + t + (END,): n for t, n in variants.items()})
 
 
# explore_log: 활동 빈도, 케이스 길이, 상위 variant를 출력
def explore_log(log, variants):
    n_case = sum(variants.values())
    print("\n[활동별 빈도]")
    for act, n in Counter(a for _, a, _ in log).most_common():
        print(f"  {act:25s} {n:5d}")
    lens = sorted(len(evs) for evs in traces_of(log).values())
    q = statistics.quantiles(lens, n=4)
    print("\n[케이스 길이(이벤트 수) 분포]")
    print(f"  건수 {len(lens)}, 평균 {statistics.mean(lens):.2f}, 표준편차 {statistics.stdev(lens):.2f}, "
          f"최소 {lens[0]}, 25% {q[0]:.0f}, 중앙값 {q[1]:.0f}, 75% {q[2]:.0f}, 최대 {lens[-1]}")
    print("\n[상위 변형과 누적 커버리지]")
    cum = 0
    for i, (t, n) in enumerate(variants.most_common(10), 1):
        cum += n
        print(f"  {i:2d}. {n:4d}건 ({n/n_case:6.2%}, 누적 {cum/n_case:6.2%})  {' → '.join(t)}")
    for k in (10, 30, 50, 100):
        cov = sum(n for _, n in variants.most_common(k)) / n_case
        print(f"  상위 {k:3d}개 변형 커버리지 = {cov:.2%}")
 
 
 
 
 
 
################# HEURISTIC MINER #################
# dep_th: |Dependency measure|의 기준값
def heuristic_miner(variants, dep_th=0.9, min_freq=1):
    acts = sorted({a for t in variants for a in t})
    # Step 1. directly-follows 빈도 세기 (variant 건수만큼 더함), l2는 a→b→a 반복 횟수
    df_, l2 = Counter(), Counter()
    for t, n in variants.items():
        for i in range(len(t) - 1):
            df_[(t[i], t[i+1])] += n
        for i in range(len(t) - 2):
            if t[i] == t[i+2] and t[i] != t[i+1]:
                l2[(t[i], t[i+1])] += n
    # Step 2. Dependency measure 계산 (a≠b일 때와 a=b 자기 반복일 때를 나눠 계산)
    dep = {}
    for a in acts:
        for b in acts:
            ab, ba = df_[(a, b)], df_[(b, a)]
            dep[(a, b)] = ab / (ab + 1) if a == b else (ab - ba) / (ab + ba + 1)
    # Step 3. 기준값 이상인 관계만 arc로 남기기 (빈도가 낮은 우연한 순서 제거)
    arcs = set()
    for (a, b), v in dep.items():
        if v >= dep_th and df_[(a, b)] >= min_freq:
            arcs.add((a, b))
    # 길이 2 반복(a→b→a): 자기 반복이 없는 활동끼리만 양방향 arc 추가
    for a in acts:
        for b in acts:
            if a < b and df_[(a, a)] == 0 and df_[(b, b)] == 0:
                v = (l2[(a, b)] + l2[(b, a)]) / (l2[(a, b)] + l2[(b, a)] + 1)
                if v >= dep_th and l2[(a, b)] + l2[(b, a)] >= min_freq:
                    arcs |= {(a, b), (b, a)}
    # 연결이 끊긴 활동은 의존도가 가장 높은 arc 하나로 이어 줌 (그래프가 끊기는 단점 보완)
    for a in acts:
        if a != END and not any(x == a for x, _ in arcs):
            arcs.add((a, max((b for b in acts if b != a), key=lambda b: dep[(a, b)])))
        if a != START and not any(y == a for _, y in arcs):
            arcs.add((max((b for b in acts if b != a), key=lambda b: dep[(b, a)]), a))
    return dict(acts=acts, df=df_, dep=dep, arcs=arcs)
 
 
 
 
################# PETRI NET 변환 #################
# 의존 그래프를 Token-based Replay가 돌아갈 수 있는 Petri net으로 바꾸기
# parallel: 두 활동을 병렬(AND)로 볼지 판단
#   (arc가 없고, 양쪽 순서가 모두 관찰되며, 한쪽이 압도적이지 않고, 함께 나온 빈도가 충분할 때)
# groups: 병렬이 아닌 활동끼리 같은 place(XOR)로 묶기
# count_places: place 수 세기 (출력 묶음 + 입력 묶음 + source, sink 2개)
def to_petri_net(arcs, df_, and_th=0.1):
    succ, pred = defaultdict(set), defaultdict(set)
    for a, b in arcs:
        succ[a].add(b); pred[b].add(a)
    def parallel(x, y, base):
        if (x, y) in arcs or (y, x) in arcs or df_[(x, y)] == 0 or df_[(y, x)] == 0:
            return False
        xy, yx = df_[(x, y)], df_[(y, x)]
        if abs(xy - yx) / (xy + yx + 1) >= 0.5:
            return False
        return (df_[(x, y)] + df_[(y, x)]) / (base + 1) >= and_th
    def groups(items, is_par):
        gs = []
        for x in sorted(items):
            for g in gs:
                if not any(is_par(x, y) for y in g):
                    g.add(x); break
            else:
                gs.append({x})
        return gs
    net = {"out": {}, "in": {}}
    for a in set(succ) | set(pred):
        net["out"][a] = groups(succ[a], lambda y1, y2: parallel(y1, y2, df_[(a, y1)] + df_[(a, y2)]))
        net["in"][a] = groups(pred[a], lambda x1, x2: parallel(x1, x2, df_[(x1, a)] + df_[(x2, a)]))
    return net
 
def count_places(net):
    return sum(len(g) for g in net["out"].values()) + sum(len(g) for g in net["in"].values()) + 2
 
 
 
################# TOKEN-BASED REPLAY #################
# 환자 경로를 Petri net 위에서 토큰을 움직이며 재생함
# 토큰을 만들면 p, 쓰면 c, 필요한데 없으면 m, 끝까지 남으면 r로 셈
# fitness는 수업 자료의 공식 사용: ½(1 − m/c) + ½(1 − r/p)
def token_replay(net, variants):
    rows, P, C, M, R = [], 0, 0, 0, 0
    miss_at, remain_at = Counter(), Counter()
    for trace, n in variants.items():
        mark = Counter({("source",): 1}); p, c, m = 1, 0, 0   # 시작: source place에 토큰 1개
        for t in trace:
            in_groups = net["in"].get(t, [])
            if t == START:
                in_places = [("source",)]
            else:
                in_places = [("i", t, k) for k in range(len(in_groups))]
            # 활동을 실행하려면 입력 place마다 토큰이 1개씩 필요
            for k, ip in enumerate(in_places):
                # 토큰이 없으면 앞 활동의 출력 place에서 τ를 발화시켜 가져옴
                if mark[ip] == 0 and t != START:
                    for a in sorted(in_groups[k]):
                        for j, g in enumerate(net["out"].get(a, [])):
                            if t in g and mark[("o", a, j)] > 0:
                                mark[("o", a, j)] -= 1; c += 1
                                mark[ip] += 1; p += 1
                                break
                        if mark[ip] > 0:
                            break
                if mark[ip] == 0:                 # 그래도 없으면 missing 토큰으로 셈
                    m += 1; mark[ip] += 1; miss_at[t] += n
                mark[ip] -= 1; c += 1
            # 활동을 실행한 뒤 출력 place마다 토큰을 만듦
            if t == END:
                mark[("sink",)] += 1; p += 1
            else:
                for j in range(len(net["out"].get(t, []))):
                    mark[("o", t, j)] += 1; p += 1
        # 마지막에 sink 토큰을 소비하고, 남은 토큰은 remaining으로 셈
        if mark[("sink",)] == 0:
            m += 1; mark[("sink",)] += 1
        mark[("sink",)] -= 1; c += 1
        r = sum(mark.values())
        for pl, k in mark.items():
            if k > 0:
                remain_at[f"{pl[1]}의 출력 place" if pl[0] == "o" else f"{pl[1]}의 입력 place"] += k * n
        f = 0.5 * (1 - m / c) + 0.5 * (1 - r / p)
        rows.append(dict(variant=" → ".join(trace[1:-1]), freq=n,
                         p=p, c=c, m=m, r=r, fitness=round(f, 4)))
        P += p * n; C += c * n; M += m * n; R += r * n
    total = 0.5 * (1 - M / C) + 0.5 * (1 - R / P)
    res = sorted(rows, key=lambda x: -x["freq"])
    return res, dict(p=P, c=C, m=M, r=R, fitness=round(total, 4)), miss_at, remain_at
 
 
 
################# GENETIC MINER #################
# 개체 하나 = arc 집합 (수업의 process tree 대신 단순화)
# pop_size 개체 수, gens 세대 수, pc 교차 확률, pm 변이 확률, elite 엘리트 수, penalty arc 1개당 페널티
def genetic_miner(variants, pop_size=30, gens=40, pc=0.8, pm=0.2,
                  elite=2, penalty=0.002, top_k=30, seed=42):
    rnd = random.Random(seed)                   # seed 고정 → 실행할 때마다 같은 결과
    acts = sorted({a for t in variants for a in t})
    df_ = Counter()
    for t, n in variants.items():
        for i in range(len(t) - 1):
            df_[(t[i], t[i+1])] += n
    top = dict(variants.most_common(top_k))    # 계산량 때문에 상위 variant로만 적합도 평가
    dfr = [k for k, v in df_.items() if v > 0]  # arc 후보: 로그에서 실제로 관찰된 순서
 
    # fitness: 적합도 계산 (replay fitness − arc 수 × 페널티로 복잡한 모델 억제)
    def fitness(ind):
        _, tot, _, _ = token_replay(to_petri_net(ind, df_), top)
        return tot["fitness"] - penalty * len(ind)
 
    # repair: 모든 활동에 들어오고 나가는 arc가 있도록 보정
    def repair(x):
        x = set(x)
        for a in acts:
            if a != END and not any(e[0] == a for e in x):
                x.add(rnd.choice([e for e in dfr if e[0] == a]))
            if a != START and not any(e[1] == a for e in x):
                x.add(rnd.choice([e for e in dfr if e[1] == a]))
        return frozenset(x)
 
    # random_ind: 초기화 (관찰된 arc를 50% 확률로 골라 무작위 모델 생성)
    def random_ind():
        return repair(e for e in dfr if rnd.random() < 0.5)
 
    # crossover: 교차 (활동마다 두 부모의 출력 arc를 50% 확률로 맞바꿈)
    def crossover(x, y):
        cx, cy = set(), set()
        for a in acts:
            ox = {e for e in x if e[0] == a}; oy = {e for e in y if e[0] == a}
            if rnd.random() < 0.5: ox, oy = oy, ox
            cx |= ox; cy |= oy
        return frozenset(cx), frozenset(cy)
 
    # mutate: 변이 (활동마다 pm 확률로 arc 하나를 지우거나 추가)
    def mutate(x):
        x = set(x)
        for a in acts:
            if a != END and rnd.random() < pm:
                outs = sorted(e for e in x if e[0] == a)
                if outs and rnd.random() < 0.5:
                    x.discard(rnd.choice(outs))
                else:
                    x.add(rnd.choice([e for e in dfr if e[0] == a]))
        return repair(x)
 
    # tournament: 선택 (무작위로 2개를 뽑아 적합도가 높은 쪽을 부모로)
    def tournament(pop, fits):
        i, j = rnd.randrange(len(pop)), rnd.randrange(len(pop))
        return pop[i] if fits[i] > fits[j] else pop[j]
 
    pop = [random_ind() for _ in range(pop_size)]
    history = []                                # 세대별 (best, 평균) 적합도 기록 → 그래프용
    for g in range(gens):
        fits = [fitness(i) for i in pop]        # 적합도 계산
        order = sorted(range(pop_size), key=lambda i: -fits[i])
        history.append((fits[order[0]], sum(fits) / pop_size))
        print(f"  세대 {g:2d} | best = {fits[order[0]]:.4f} | 평균 = {sum(fits)/pop_size:.4f}"
              f" | arc 수 = {len(pop[order[0]])}")
        new = [pop[i] for i in order[:elite]]   # 엘리트 보존: 상위 2개는 그대로 다음 세대로
        while len(new) < pop_size:              # 나머지는 선택 → 교차 → 변이로 채움
            x, y = tournament(pop, fits), tournament(pop, fits)
            if rnd.random() < pc:
                x, y = crossover(x, y)
            new += [mutate(x), mutate(y)]
        pop = new[:pop_size]
    # 종료: 마지막 개체군을 한 번 더 평가해 가장 좋은 모델을 반환 (그래서 세대 59의 arc 수와 다를 수 있음)
    fits = [fitness(i) for i in pop]
    return pop[max(range(pop_size), key=lambda i: fits[i])], df_, history
 
 
# 결과 출력 도우미
# show_model: arc 목록 출력 (Heuristic은 의존도도 함께)
# print_rows: variant별 replay 결과 표 출력
# show_replay: 전체 fitness와 missing·remaining이 많은 곳, fitness가 낮은 variant 출력
def show_model(arcs, dep=None):
    for a, b in sorted(arcs):
        extra = f"  dep={dep[(a, b)]:.3f}" if dep else ""
        print(f"  {a:35s} -> {b:35s}{extra}")
 
def print_rows(rows):
    print(f"  {'freq':>5} {'p':>4} {'c':>4} {'m':>3} {'r':>3} {'fitness':>8}  variant")
    for x in rows:
        print(f"  {x['freq']:5d} {x['p']:4d} {x['c']:4d} {x['m']:3d} {x['r']:3d} {x['fitness']:8.4f}  {x['variant']}")
 
def show_replay(res, tot, miss_at, remain_at, n=10, min_freq=5):
    print_rows(res[:n])
    print("전체:", tot)
    print("missing token 발생 활동(케이스 가중):", miss_at.most_common(5))
    print("remaining token 남은 place(케이스 가중):", remain_at.most_common(5))
    print(f"fitness 낮은 변형(빈도 {min_freq}건 이상):")
    print_rows(sorted([x for x in res if x["freq"] >= min_freq], key=lambda x: x["fitness"])[:5])
 
 
 
 
# 시각화 (외부 패키지 없이 SVG 파일로 직접 그림)
# SHORT: 그림 속 활동 이름을 두 줄로 나눠 표시
SHORT = {
    START: ["START"], END: ["END"],
    "Admit from ED": ["Admit", "from ED"], "Admit from Ward": ["Admit", "from Ward"],
    "Admit from OR": ["Admit", "from OR"], "Admit from Other": ["Admit", "from Other"],
    "Culture Taken": ["Culture", "Taken"], "Imaging": ["Imaging"],
    "IV Fluids": ["IV Fluids"], "Antibiotics": ["Antibiotics"], "Oxygen/NIV": ["Oxygen /", "NIV"],
    "Mechanical Ventilation": ["Mechanical", "Ventilation"], "Vasopressors": ["Vaso-", "pressors"],
    "Transfusion": ["Transfusion"], "Dialysis": ["Dialysis"],
    "Discharge to Ward": ["Discharge", "to Ward"], "Discharge Home": ["Discharge", "Home"],
    "Death in ICU": ["Death", "in ICU"], "Transfer Out": ["Transfer", "Out"],
}
 
# POS: 노드 위치 고정 (왼쪽 입실 -> 오른쪽 퇴실)
POS = {
    START: (0, 0),
    "Admit from ED": (1, 1.8), "Admit from Ward": (1, 0.6), "Admit from OR": (1, -0.6), "Admit from Other": (1, -1.8),
    "Culture Taken": (2.3, 2.2), "Imaging": (2.3, -2.2),
    "IV Fluids": (3.3, 1.0), "Antibiotics": (3.6, 2.6), "Oxygen/NIV": (3.3, -1.0),
    "Mechanical Ventilation": (4.6, -2.4), "Vasopressors": (4.6, 0.9),
    "Transfusion": (5.5, 2.6), "Dialysis": (5.5, -1.2),
    "Discharge to Ward": (6.6, 1.8), "Discharge Home": (6.6, 0.6),
    "Transfer Out": (6.6, -0.6), "Death in ICU": (6.6, -1.8), END: (7.6, 0),
}
# save_svg: 그림을 SVG 파일로 저장
def save_svg(body, w, h, filename):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
           f'viewBox="0 0 {w} {h}" font-family="Arial, sans-serif">'
           '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="12" '
           'markerHeight="12" markerUnits="userSpaceOnUse" orient="auto-start-reverse">'
           '<path d="M0,0 L10,5 L0,10 z" fill="#555"/></marker></defs>'
           f'<rect width="{w}" height="{h}" fill="white"/>{body}</svg>')
    with open(filename, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"그림 저장: {filename}")
 
# draw_net: 모델 그림 그리기
# 화살표 굵기는 빈도, 라벨은 빈도(의존도)이고, min_freq는 그림에 표시할지 정하는 기준일 뿐 모델은 그대로
def draw_net(arcs, df_, title, filename, dep=None, min_freq=1):
    arcs = {e for e in arcs if df_[e] >= min_freq or e[0] == START or e[1] == END}
    W, H, R = 1600, 900, 42
    xmax = max(x for x, _ in POS.values())
    def xy(n):
        x, y = POS.get(n, (xmax / 2, 3.2))
        return 80 + x * (W - 160) / xmax, H / 2 + 25 - y * 140
    maxf = max(df_[e] for e in arcs) or 1
    parts = [f'<text x="{W/2}" y="32" font-size="20" text-anchor="middle">{escape(title)}</text>']
    for a, b in sorted(arcs, key=lambda e: df_[e]):
        width = 0.6 + 6 * (df_[(a, b)] / maxf) ** 0.5
        label = f"{df_[(a, b)]}" + (f" ({dep[(a, b)]:.2f})" if dep else "")
        (x1, y1), (x2, y2) = xy(a), xy(b)
        if a == b:
            path = f"M{x1-15},{y1-R+3} C{x1-40},{y1-R-55} {x1+40},{y1-R-55} {x1+15},{y1-R+3}"
            lx, ly = x1, y1 - R - 45
        else:
            dx, dy = x2 - x1, y2 - y1; dist = math.hypot(dx, dy)
            ux, uy = dx / dist, dy / dist
            sx, sy = x1 + ux * R, y1 + uy * R
            ex, ey = x2 - ux * (R + 3), y2 - uy * (R + 3)
            cx, cy = (sx + ex) / 2 - uy * dist * 0.12, (sy + ey) / 2 + ux * dist * 0.12
            path = f"M{sx:.1f},{sy:.1f} Q{cx:.1f},{cy:.1f} {ex:.1f},{ey:.1f}"
            lx, ly = 0.25 * sx + 0.5 * cx + 0.25 * ex, 0.25 * sy + 0.5 * cy + 0.25 * ey
        parts.append(f'<path d="{path}" fill="none" stroke="#555" stroke-width="{width:.1f}" '
                     f'stroke-opacity="0.8" marker-end="url(#arr)"/>')
        parts.append(f'<rect x="{lx-len(label)*3.2:.1f}" y="{ly-8:.1f}" width="{len(label)*6.4:.1f}" '
                     f'height="14" fill="white" fill-opacity="0.85"/>'
                     f'<text x="{lx:.1f}" y="{ly+3:.1f}" font-size="10" text-anchor="middle">{label}</text>')
    colors = {"Admit": "#e3f0e3", "Discharge": "#fdf0d8", "Death": "#f8d7d7", "Transfer": "#fdf0d8"}
    for n in sorted({x for e in arcs for x in e}):
        x, y = xy(n)
        fill = next((c for k, c in colors.items() if n.startswith(k)), "#dbe9f6")
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{R}" fill="{fill}" stroke="#2b5c8a" stroke-width="2"/>')
        lines = SHORT.get(n, [n])
        for i, t in enumerate(lines):
            parts.append(f'<text x="{x:.1f}" y="{y + 4 + (i - (len(lines)-1)/2) * 13:.1f}" '
                         f'font-size="11" text-anchor="middle">{escape(t)}</text>')
    save_svg("".join(parts), W, H, filename)
 
# draw_ga_history: Genetic Miner의 세대별 best·평균 적합도 그래프 그리기
def draw_ga_history(history, filename):
    W, H, L, T, Rm, B = 900, 500, 80, 60, 30, 60
    best = [h[0] for h in history]; avg = [h[1] for h in history]
    lo, hi = math.floor(min(avg) * 20) / 20, math.ceil(max(best) * 20) / 20
    n = len(history)
    X = lambda i: L + i * (W - L - Rm) / (n - 1)
    Y = lambda v: T + (hi - v) * (H - T - B) / (hi - lo)
    parts = [f'<text x="{W/2}" y="32" font-size="18" text-anchor="middle">Genetic Miner: fitness by generation</text>']
    k = 0
    while lo + k * 0.025 <= hi + 1e-9:
        v = lo + k * 0.025
        parts.append(f'<line x1="{L}" x2="{W-Rm}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#e5e5e5"/>'
                     f'<text x="{L-8}" y="{Y(v)+4:.1f}" font-size="11" text-anchor="end">{v:.3f}</text>')
        k += 1
    for i in range(0, n, 10):
        parts.append(f'<text x="{X(i):.1f}" y="{H-B+18}" font-size="11" text-anchor="middle">{i}</text>')
    parts.append(f'<line x1="{L}" x2="{W-Rm}" y1="{H-B}" y2="{H-B}" stroke="#333"/>'
                 f'<line x1="{L}" x2="{L}" y1="{T}" y2="{H-B}" stroke="#333"/>'
                 f'<text x="{(L+W-Rm)/2}" y="{H-15}" font-size="13" text-anchor="middle">Generation</text>'
                 f'<text x="20" y="{(T+H-B)/2}" font-size="13" text-anchor="middle" '
                 f'transform="rotate(-90 20 {(T+H-B)/2})">Fitness (replay fitness - arc penalty)</text>')
    for vals, color, name, dy in ((best, "#1f77b4", "Best fitness", 0), (avg, "#ff7f0e", "Average fitness", 20)):
        pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(vals))
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"/>')
        parts += [f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="2.5" fill="{color}"/>' for i, v in enumerate(vals)]
        parts.append(f'<line x1="{L+20}" x2="{L+45}" y1="{T+15+dy}" y2="{T+15+dy}" stroke="{color}" stroke-width="2"/>'
                     f'<text x="{L+52}" y="{T+19+dy}" font-size="12">{name}</text>')
    save_svg("".join(parts), W, H, filename)
 
# draw_eda: EDA 그림 (치료 활동별 기록된 체류 수, 퇴실 결과)
# 같은 활동은 체류당 처음 1번만 남겼으므로 활동별 이벤트 수 = 그 활동이 기록된 체류 수
EDA_KO = {
    "Antibiotics": "항생제", "Oxygen/NIV": "산소·비침습 환기", "IV Fluids": "수액",
    "Culture Taken": "배양검사", "Mechanical Ventilation": "인공호흡", "Imaging": "영상검사",
    "Vasopressors": "승압제", "Transfusion": "수혈", "Dialysis": "투석",
    "Discharge to Ward": "병동 이동", "Transfer Out": "전원",
    "Death in ICU": "ICU 내 사망", "Discharge Home": "자택 퇴원",
}

def draw_eda(log, filename):
    n_case = len({cid for cid, _, _ in log})
    count = Counter(act for _, act, _ in log)
    treats = sorted(TIE_ORDER, key=lambda a: -count[a])
    disch = sorted(["Discharge to Ward", "Transfer Out", "Death in ICU", "Discharge Home"],
                   key=lambda a: -count[a])
    W, H = 1200, 470
    parts = []

    # 막대 패널 하나 그리기 (x0: 패널 왼쪽 끝, label_w: 활동 이름 칸 너비, bar_w: 가장 긴 막대 길이)
    def panel(acts, title, x0, label_w, bar_w, color_of, pct_fmt):
        top, bottom = 70, H - 30
        step = (bottom - top) / len(acts)
        bar_h = step * 0.72
        maxv = max(count[a] for a in acts)
        parts.append(f'<text x="{x0 + label_w + bar_w / 2:.1f}" y="40" font-size="17" '
                     f'text-anchor="middle">{escape(title)}</text>')
        parts.append(f'<line x1="{x0 + label_w}" x2="{x0 + label_w}" y1="{top - 5}" y2="{bottom}" stroke="#333"/>')
        for i, a in enumerate(acts):
            v = count[a]
            y = top + i * step + (step - bar_h) / 2
            w = bar_w * v / maxv
            parts.append(f'<text x="{x0 + label_w - 10}" y="{y + bar_h / 2 + 5:.1f}" font-size="14" '
                         f'text-anchor="end">{escape(EDA_KO[a])}</text>')
            parts.append(f'<rect x="{x0 + label_w}" y="{y:.1f}" width="{w:.1f}" height="{bar_h:.1f}" '
                         f'fill="{color_of(a)}"/>')
            parts.append(f'<text x="{x0 + label_w + w + 8:.1f}" y="{y + bar_h / 2 + 5:.1f}" font-size="13">'
                         f'{v} ({v / n_case:{pct_fmt}})</text>')

    panel(treats, f"치료 활동별 기록된 체류 수 (전체 {n_case}건)", 0, 150, 470,
          lambda a: "#4a7fb5", ".0%")
    panel(disch, "퇴실 결과", 730, 110, 260,
          lambda a: "#d9534f" if a == "Death in ICU" else "#e0a458", ".1%")
    # 한글이 깨지지 않도록 한글 글꼴을 지정해서 감쌈
    body = ('<g font-family="Malgun Gothic, AppleGothic, Noto Sans CJK KR, sans-serif">'
            + "".join(parts) + "</g>")
    save_svg(body, W, H, filename)


# 추가 분석 (보고서 본문에는 사용하지 않음)
# Q1: 배양검사와 항생제 중 무엇이 먼저 기록됐는지, Q2: 퇴실 결과별 평균 fitness
def clinical_questions(log, res_by_variant):
    before = same = after = 0
    for evs in traces_of(log).values():
        t = {a: ts for a, ts in evs}
        if "Culture Taken" in t and "Antibiotics" in t:
            if t["Culture Taken"] < t["Antibiotics"]: before += 1
            elif t["Culture Taken"] == t["Antibiotics"]: same += 1
            else: after += 1
    n = before + same + after
    print(f"[Q1] 배양검사와 항생제가 모두 있는 체류 {n}건: 배양검사가 먼저 {before}건({before/n:.1%}), "
          f"같은 시각 기록 {same}건({same/n:.1%}), 항생제가 먼저 {after}건({after/n:.1%})")
    print("[Q2] 퇴실 결과별 Token replay fitness (Heuristic 모델 기준)")
    agg = defaultdict(lambda: [0, 0.0, 0])
    for x in res_by_variant:
        steps = x["variant"].split(" → ")
        g = agg[steps[-1]]
        g[0] += x["freq"]; g[1] += x["fitness"] * x["freq"]; g[2] += len(steps) * x["freq"]
    print(f"  {'퇴실 결과':20s} {'케이스수':>6} {'평균fitness':>10} {'평균이벤트수':>10}")
    for k in sorted(agg):
        c, f, e = agg[k]
        print(f"  {k:20s} {c:6d} {f/c:10.4f} {e/c:10.2f}")
 
# 실행부
if __name__ == "__main__":
    DEP_TH = 0.6   # |Dependency measure| 기준값 (0.5~0.95 중 fitness가 가장 높았던 값)
 
    # [0] 이벤트 로그 생성과 탐색
    print("=" * 90); print("[0] eICU 감염 환자 이벤트 로그 생성 및 탐색")
    log = build_event_log()
    print("  Case ID  Activity                  Timestamp")
    for cid, act, t in log[:10]:
        print(f"  {cid:7d}  {act:25s} {fmt_time(t)}")
    print(f"케이스 수 = {len({c for c, _, _ in log})}, 이벤트 수 = {len(log)}, "
          f"활동 수 = {len({a for _, a, _ in log})}")
    raw = get_variants(log)
    print(f"변형(variant) 수 = {len(raw)}")
    explore_log(log, raw)
    variants = add_start_end(raw)
 
    # Heuristic Miner -> Petri net 변환
    print("=" * 90); print(f"[1] Heuristic Miner (의존도 임계값 {DEP_TH})")
    hm = heuristic_miner(variants, dep_th=DEP_TH)
    print(f"의존 arc {len(hm['arcs'])}개:")
    show_model(hm["arcs"], hm["dep"])
    net_h = to_petri_net(hm["arcs"], hm["df"])
    print(f"\nPetri net 변환: place {count_places(net_h)}개")
 
    # Heuristic 모델의 Token-based Replay
    print("=" * 90); print("[3] Token-based Replay — Heuristic Miner 모델")
    res_h, tot_h, miss_h, rem_h = token_replay(net_h, variants)
    show_replay(res_h, tot_h, miss_h, rem_h)
 
    # 기준값별 arc 수와 fitness 비교 (0.6을 고른 근거)
    print("=" * 90); print("[1-1] 의존도 임계값 민감도 분석")
    print(f"  {'임계값':>6} {'arc수':>5} {'place수':>7} {'fitness':>8}")
    for th in (0.5, 0.6, 0.7, 0.8, 0.9, 0.95):
        h = heuristic_miner(variants, dep_th=th)
        net = to_petri_net(h["arcs"], h["df"])
        _, tot, _, _ = token_replay(net, variants)
        print(f"  {th:6.2f} {len(h['arcs']):5d} {count_places(net):7d} {tot['fitness']:8.4f}")
 
    # 같은 시각 기록 비율과, 정렬 규칙을 뒤집었을 때 모델이 얼마나 달라지는지
    print("=" * 90); print("[1-2] 동시 기록(tie) 처리 규칙에 대한 민감도 분석")
    ties, pairs = tie_rate(log)
    print(f"연속된 치료 이벤트 {pairs}쌍 중 같은 시각 기록 = {ties}쌍 ({ties/pairs:.1%})")
    rev = {a: -i for a, i in TIE_ORDER.items()}
    log_rev = build_event_log(tie_order=rev, save=False)
    v_rev = add_start_end(get_variants(log_rev))
    h_rev = heuristic_miner(v_rev, dep_th=DEP_TH)
    _, tot_rev, _, _ = token_replay(to_petri_net(h_rev["arcs"], h_rev["df"]), v_rev)
    common = len(hm["arcs"] & h_rev["arcs"])
    print(f"임상 우선순위 규칙: arc {len(hm['arcs'])}개, fitness {tot_h['fitness']}")
    print(f"역순 규칙         : arc {len(h_rev['arcs'])}개, fitness {tot_rev['fitness']}")
    print(f"두 모델의 공통 arc = {common}개 ({common/len(hm['arcs']):.1%})")
 
    # Genetic Miner (상위 100개 variant로 평가, 60세대)
    print("=" * 90); print("[2] Genetic Miner")
    best, df_g, history = genetic_miner(variants, top_k=100, gens=60)
    print(f"최종 모델 arc {len(best)}개:")
    show_model(best)
    net_g = to_petri_net(best, df_g)
 
    # Genetic 모델의 Token-based Replay
    print("=" * 90); print("[3] Token-based Replay — Genetic Miner 모델")
    show_replay(*token_replay(net_g, variants))
 
    # 추가 분석
    print("=" * 90); print("[5] 추가 분석")
    clinical_questions(log, res_h)
 
    # 그림 4개 저장 후 브라우저로 열기
    print("=" * 90); print("[4] 시각화")
    draw_net(hm["arcs"], hm["df"], f"Heuristic Miner (threshold {DEP_TH}) - infection patients in ICU, label: frequency (dependency)",
             os.path.join(BASE, "fig1_heuristic_net.svg"), dep=hm["dep"])
    draw_net(hm["arcs"], hm["df"], f"Heuristic Miner (threshold {DEP_TH}) - only arcs with frequency >= 10",
             os.path.join(BASE, "fig1b_heuristic_net_frequent.svg"), dep=hm["dep"], min_freq=10)
    draw_eda(log, os.path.join(BASE, "fig0_eda.svg"))
    draw_ga_history(history, os.path.join(BASE, "fig2_ga_fitness.svg"))
    draw_net(best, df_g, "Genetic Miner (best individual) - label: frequency",
             os.path.join(BASE, "fig3_genetic_net.svg"))
    for name in ("fig0_eda.svg", "fig1_heuristic_net.svg", "fig1b_heuristic_net_frequent.svg",
                 "fig2_ga_fitness.svg", "fig3_genetic_net.svg"):
        webbrowser.open(Path(BASE, name).as_uri())