import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from statsmodels.graphics.gofplots import qqplot
from statsmodels.tools import add_constant
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.outliers_influence import variance_inflation_factor


plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False

PATH = "hn21_small.csv"  # SAS 코드 마지막 단계에서 내보낸 CSV


raw = pd.read_csv(PATH)
raw.columns = raw.columns.str.upper()
print(raw.shape)

region_1 = raw[raw["REGION"].isin([1, 4, 9])]
region_2 = raw[~raw["REGION"].isin([1, 4, 9])]
print("수도권:", len(region_1), "/ 비수도권:", len(region_2))

city = raw[
    raw["REGION"].notna()
    & raw["OR1"].isin([1, 2, 3, 4, 5])
    & raw["OR1_2"].isin([0, 1])
    & raw["O_TC"].between(0, 32)
    & raw["AGE"].notna()
].copy()

city["REGION"] = np.where(city["REGION"].isin([1, 4, 9]), 0, 1)
city["OR1_1"] = city["OR1"]
city["OR1_1_1"] = 1 - city["OR1_2"]
city["O_TC_1"] = pd.cut(
    city["O_TC"], bins=[-1, 8, 16, 24, 32], labels=[3, 2, 1, 0]
).astype(int)

# HEALTHY_TEETH: 1~9점, 점수가 높을수록 구강건강이 나쁨
# (OR1 1=매우좋음~5=매우나쁨, 검진 미수검 +1, 자연치아가 적을수록 +)
city["HEALTHY_TEETH"] = (
    city["OR1_1"] + city["OR1_1_1"] + city["O_TC_1"]
).astype(int)
city["CASE"] = pd.cut(
    city["HEALTHY_TEETH"], bins=[0, 3, 6, 9], labels=["좋음", "보통", "나쁨"]
)

city = city[["ID", "REGION", "AGE", "OR1", "OR1_2", "O_TC",
             "OR1_1", "OR1_1_1", "O_TC_1", "HEALTHY_TEETH", "CASE"]]
print("분석 대상:", len(city), "/ 나이 범위:", city["AGE"].min(), "~", city["AGE"].max())

def freq(s):
    n = s.value_counts().sort_index()
    return pd.DataFrame({"빈도": n, "백분율": (n / n.sum() * 100).round(2)})

print(freq(city["HEALTHY_TEETH"]))
print(freq(city["REGION"]))
print(pd.crosstab(city["HEALTHY_TEETH"], city["REGION"], margins=True))

tab = pd.crosstab(city["CASE"], city["REGION"])
print(tab)
print((tab / tab.sum() * 100).round(2))

chi2, p, dof, _ = stats.chi2_contingency(tab, correction=False)
print(f"카이제곱 = {chi2:.2f}, 자유도 = {dof}, p = {p:.4g}")



g0 = city.loc[city["REGION"] == 0, "HEALTHY_TEETH"].astype(float)
g1 = city.loc[city["REGION"] == 1, "HEALTHY_TEETH"].astype(float)

b = stats.bartlett(g0, g1)
print(f"Bartlett: 통계량 = {b.statistic:.4f}, p = {b.pvalue:.4f}")

print(city.groupby("REGION")["HEALTHY_TEETH"].agg(["count", "mean", "std"]).round(4))

for name, equal in [("Pooled", True), ("Satterthwaite", False)]:
    t = stats.ttest_ind(g0, g1, equal_var=equal)
    print(f"{name}: t = {t.statistic:.2f}, df = {t.df:.1f}, p = {t.pvalue:.4g}")

m1 = smf.ols("HEALTHY_TEETH ~ REGION", data=city).fit()
print(m1.summary())

grid = pd.DataFrame({"REGION": np.linspace(0, 1, 50)})
band = m1.get_prediction(grid).summary_frame(alpha=0.05)

fig, ax = plt.subplots(figsize=(7, 5))
ax.scatter(city["REGION"], city["HEALTHY_TEETH"], s=10, alpha=0.2)
ax.plot(grid["REGION"], band["mean"], color="navy", label="회귀선")
ax.fill_between(grid["REGION"], band["mean_ci_lower"], band["mean_ci_upper"],
                alpha=0.4, label="95% 신뢰구간")
ax.plot(grid["REGION"], band["obs_ci_lower"], "--", color="gray", label="95% 예측구간")
ax.plot(grid["REGION"], band["obs_ci_upper"], "--", color="gray")
ax.set(xticks=[0, 1], xticklabels=["수도권", "비수도권"],
       xlabel="지역", ylabel="HEALTHY_TEETH")
ax.legend()
plt.show()


# OR1은 만19세 이상만 조사하므로 CITY는 이미 19~80세 성인만 포함.
# 추가분석(ADULT = AGE >= 19)과 기준을 맞추기 위해 >= 19 사용
adult = city[city["AGE"] >= 19].copy()
m2 = smf.ols("HEALTHY_TEETH ~ REGION + AGE", data=adult).fit()
print(m2.summary())

X = add_constant(adult[["REGION", "AGE"]])
for i, name in enumerate(X.columns):
    if name != "const":
        print(f"VIF {name}: {variance_inflation_factor(X.values, i):.5f}")

city_out = adult.assign(
    PRED=m2.fittedvalues,
    R=m2.get_influence().resid_studentized_internal,
)

fig, ax = plt.subplots(1, 2, figsize=(12, 5))
qqplot(m2.resid, line="s", ax=ax[0], markersize=3)
ax[0].set_title("잔차 Q-Q plot")
ax[1].scatter(city_out["PRED"], city_out["R"], s=8, alpha=0.4)
ax[1].axhline(0, color="red")
ax[1].set(title="잔차 그림", xlabel="예측값", ylabel="표준화 잔차")
plt.tight_layout()
plt.show()



city_all = raw[["ID", "REGION", "AGE", "KSTRATA", "PSU", "WT_OE"]].merge(
    city[["ID", "HEALTHY_TEETH"]], on="ID", how="left"
)
city_all["REGION"] = np.where(city_all["REGION"].isin([1, 4, 9]), 0, 1)
city_all["ADULT"] = (city_all["AGE"] >= 19).astype(int)


def surveyreg(df, y, xvars, domain):
    df = df[df["WT_OE"] > 0].reset_index(drop=True)
    use = ((df[domain] == 1) & df[[y] + xvars].notna().all(axis=1)).to_numpy()

    X = np.column_stack([np.ones(len(df)), df[xvars].fillna(0)])
    Y = df[y].fillna(0).to_numpy()
    w = df["WT_OE"].to_numpy() * use

    bread = np.linalg.inv(X.T @ (X * w[:, None]))
    beta = bread @ (X.T @ (w * Y))

    score = pd.DataFrame(X * (w * (Y - X @ beta))[:, None])
    psu_sum = score.groupby([df["KSTRATA"], df["PSU"]]).sum()

    meat = np.zeros((X.shape[1], X.shape[1]))
    for _, z in psu_sum.groupby(level=0):
        n_h = len(z)
        if n_h > 1:
            c = (z - z.mean()).to_numpy()
            meat += n_h / (n_h - 1) * c.T @ c

    n, k = use.sum(), X.shape[1]
    cov = bread @ meat @ bread * (n - 1) / (n - k)
    se = np.sqrt(np.diag(cov))

    dof = len(psu_sum) - df["KSTRATA"].nunique()
    t = beta / se
    crit = stats.t.ppf(0.975, dof)
    print(f"n = {n}, 자유도 = {dof}")
    return pd.DataFrame(
        {"계수": beta, "표준오차": se, "t": t,
         "p값": 2 * stats.t.sf(np.abs(t), dof),
         "95% 하한": beta - crit * se, "95% 상한": beta + crit * se},
        index=["절편"] + xvars,
    ).round(4)


print(surveyreg(city_all, "HEALTHY_TEETH", ["REGION", "AGE"], "ADULT"))