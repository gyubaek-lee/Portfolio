# 월별 판매전력량 시계열 분석
# 분석자료 : 월별 판매전력량 (2018.01 ~ 2024.12), 한국전력통계
# 필요 패키지 : readxl, car, forecast
#   install.packages(c("readxl", "car", "forecast"))
# 데이터 파일(판매전력량_추이(2018~2024).xlsx)을 이 코드와 같은 폴더에 두고 실행



############################ 0. 데이터 불러오기 ##############################

library(readxl)

df <- read_excel("판매전력량_추이(2018~2024).xlsx",
                 col_names = FALSE)

# 판매전력량 값만 추출 : 3~14행, 2~8열
power_value <- as.numeric(unlist(df[3:14, 2:8]))

# 월별 시계열 생성
power_ts <- ts(power_value,
               start = c(2018, 1),
               frequency = 12)

power_ts



###################  1. 원자료 시계열 그래프 및 설명 ###########################

plot(power_ts,
     main = "Monthly Electricity Sales",
     xlab = "Year",
     ylab = "Electricity Sales (MWh)")

# 설명
# 매년 유사한 패턴이 반복적으로 나타나고 있어 뚜렷한 계절성이 존재하는 것으로 보입니다.
# 전체적으로는 완만한 증가 추세를 나타내고 있지만 2020년경에는 판매전력량이 일시적으로 감소하는 현상이 관찰됩니다.
# 이후 다시 증가하는 모습을 보여 시기별 변동이 존재하는 것으로 판단됩니다.
# 따라서 평균 수준이 시간에 따라 변화하고 계절성이 존재하므로
# 원시계열은 정상성을 만족하지 않는 비정상 시계열로 판단되며
# 정상성을 확보하기 위한 차분과 계절성을 고려한 모형의 적용이 필요할 것으로 생각됩니다.





#####################################################
# 두번째 파트 - 1. 회귀분석
####################################################

# ----------------- 1. 데이터 생성 -----------------

time <- 1:length(power_ts)
month <- cycle(power_ts)

rdata <- data.frame(
  y = as.numeric(power_ts),
  time = time,
  month = factor(month)
)

# 시간에 따른 판매전력량 산점도
plot(y ~ time, data = rdata,
     xlab = "Time",
     ylab = "Electricity Sales",
     main = "Electricity Sales vs Time")


# ----------------- 2. 회귀모형 적합 : 절편 + 계절더미 -----------------

m1 <- lm(y ~ time + month, data = rdata)
summary(m1)

# 설명
# 시간변수와 월별 계절 더미변수를 포함한 회귀모형을 적합한 결과 모형 전체는 통계적으로 유의하였다
# 수정결정계수는 약 0.8365이며 독립변수들이 판매전력량 변동의 약 83.7%를 설명하는 것으로 나타났다. 
# 시간변수의 회귀계수는 양으로 유의하여 시간이 지남에 따라 판매전력량이 증가하는 경향을 보였다.
# 11개의 월별 더미변수 중 8월을 제외한 10개 변수가모두 통계적으로 유의하여 판매전력량에 뚜렷한 계절성이 존재함을 확인할 수 있었다


# ----------------- 3. 회귀진단 그래프 -----------------

par(mfrow = c(2,2))
plot(m1)
par(mfrow = c(1,1))

# 설명
# 회귀진단 그래프를 확인한 결과, 잔차가 0을 중심으로 비교적 고르게 분포하여 선형성 가정을 대체로 만족하는 것으로 나타났다.
# 또한 Q-Q plot에서 점들이 직선 부근에 위치하여 정규성 가정도 대체로 만족하였다.
# Scale-Location 그래프에서도 큰 패턴이 나타나지 않아 등분산성 가정 역시 크게 위배되지 않는 것으로 판단된다.
# Residuals vs Leverage 그래프에서 모형에 큰 영향을 미치는 이상치는 관찰되지 않았다.

# ----------------- 4. 잔차의 자기상관 -----------------

acf(resid(m1),
    main = "ACF of Regression Residuals")

pacf(resid(m1),
     main = "PACF of Regression Residuals")
# 설명
# 회귀모형 잔차의 ACF를 확인한 결과 초기 시차에서 자기상관계수가 신뢰구간을 벗어나
# 잔차 간 자기상관이 존재하는 것으로 나타났다.
# PACF에서는 시차 1에서만 큰 자기상관이 나타나고 이후에는 대부분 신뢰구간 내에 위치하였다.
# 따라서 잔차는 완전한 백색잡음이 아니며, 회귀모형의 독립성 가정이 완전히 만족되지는 않는 것으로 판단된다.

# ----------------- 5. Durbin-Watson 검정 -----------------


library(car)
durbinWatsonTest(m1, alternative = "positive")


# 설명
# Durbin-Watson 검정 결과 D-W 통계량은 0.8881이며, p값은 0.05 미만으로 나타났다.
# 따라서 귀무가설을 기각하고 잔차에 양의 자기상관이 존재하는 것으로 판단하였다.
# 회귀모형의 독립성 가정은 만족되지 않는 것으로 나타났다.



#########################################################
# 두번째 파트 - 2. 평활법
###########################################################

library(forecast)

plot(power_ts,
     main = "Monthly Electricity Sales",
     xlab = "Year",
     ylab = "Electricity Sales")


# ----------------- 1. 단순지수평활법 (SES) -----------------

fit_ses <- ses(power_ts, h = 12)
summary(fit_ses)

Ft_ses  <- fit_ses$fitted
err_ses <- residuals(fit_ses)

ses_result <- cbind(power_ts, Ft_ses, err_ses)
ses_result

plot(power_ts,
     main = "Simple Exponential Smoothing",
     xlab = "Year", ylab = "Electricity Sales")
lines(Ft_ses, lty = 2, lwd = 2)
legend("topleft", c("Original", "SES"), lty = c(1, 2), cex = 0.8)

accuracy(fit_ses)

acf(err_ses,
    main = "ACF of SES Residuals")

pacf(err_ses,
     main = "PACF of SES Residuals")

# 설명
# 단순지수평활법은 자료의 전체적인 평균 수준은 설명하지만,
# 월별 판매전력량의 뚜렷한 계절성을 충분히 반영하지 못하는 것으로 나타났다.
# 또한 잔차의 ACF와 PACF에서 여러 시차의 자기상관계수가 신뢰구간을 벗어나
# 잔차 간 자기상관이 존재하는 것으로 확인되었다.
# 따라서 SES 모형은 본 자료에 적합하지 않은 것으로 판단된다.



# ----------------- 2. Holt 선형 지수평활법 -----------------

fit_holt <- holt(power_ts, h = 12)
summary(fit_holt)

Ft_holt  <- fit_holt$fitted
err_holt <- residuals(fit_holt)

holt_result <- cbind(power_ts, Ft_holt, err_holt)
holt_result

plot(power_ts,
     main = "Holt Linear Exponential Smoothing",
     xlab = "Year", ylab = "Electricity Sales")
lines(Ft_holt, lty = 2, lwd = 2)
legend("topleft", c("Original", "Holt"), lty = c(1, 2), cex = 0.8)

accuracy(fit_holt)

acf(err_holt,
    main = "ACF of Holt Residuals")

pacf(err_holt,
     main = "PACF of Holt Residuals")

# 설명
# Holt 선형 지수평활법은 판매전력량의 전반적인 추세를 비교적 잘 반영하였으나,
# 월별 계절성을 충분히 설명하지 못하여 실제 자료와 평활값 사이에 차이가 나타났다.
# 또한 잔차의 ACF와 PACF에서 여러 시차의 자기상관계수가 신뢰구간을 벗어나
# 잔차 간 자기상관이 존재하는 것으로 확인되었다.
# 따라서 Holt 모형은 추세는 설명할 수 있으나 계절성을 충분히 반영하지 못하는 것으로 판단된다.



# ----------------- 3. Holt-Winters 가법모형 -----------------

fit_hw_add <- hw(power_ts, seasonal = "additive", h = 12)
summary(fit_hw_add)

Ft_hw_add  <- fit_hw_add$fitted
err_hw_add <- residuals(fit_hw_add)

hw_add_result <- cbind(power_ts, Ft_hw_add, err_hw_add)
hw_add_result

plot(power_ts,
     main = "Holt-Winters Additive",
     xlab = "Year", ylab = "Electricity Sales", lwd = 1.5)
lines(Ft_hw_add, lty = 2, lwd = 2)
legend("topleft", c("Original", "HW Additive"), lty = c(1, 2), cex = 0.8)

accuracy(fit_hw_add)

acf(err_hw_add,
    main = "ACF of Holt-Winters Additive Residuals")

pacf(err_hw_add,
     main = "PACF of Holt-Winters Additive Residuals")

# 설명
# Holt-Winters 가법모형은 판매전력량의 추세와 계절성을 동시에 반영하여 실제 자료의 변동 패턴을 비교적 잘 설명하였다.
# 또한 잔차의 ACF와 PACF에서 대부분의 자기상관계수가 신뢰구간 내에 위치하여 잔차 간 자기상관이 거의 존재하지 않는 것으로 나타났다.
# 따라서 잔차는 백색잡음의 특성을 만족하며, Holt-Winters 가법모형은 본 자료에 적합한 모형으로 판단된다.


# ----------------- 4. Holt-Winters 승법모형 -----------------

fit_hw_mul <- hw(power_ts, seasonal = "multiplicative", h = 12)
summary(fit_hw_mul)

Ft_hw_mul  <- fit_hw_mul$fitted
err_hw_mul <- residuals(fit_hw_mul)

hw_mul_result <- cbind(power_ts, Ft_hw_mul, err_hw_mul)
hw_mul_result

plot(power_ts,
     main = "Holt-Winters Multiplicative",
     xlab = "Year", ylab = "Electricity Sales", lwd = 1.5)
lines(Ft_hw_mul, lty = 2, lwd = 2)
legend("topleft", c("Original", "HW Multiplicative"), lty = c(1, 2), cex = 0.8)

accuracy(fit_hw_mul)

acf(err_hw_mul,
    main = "ACF of Holt-Winters Multiplicative Residuals")

pacf(err_hw_mul,
     main = "PACF of Holt-Winters Multiplicative Residuals")

# 설명
# Holt-Winters 승법모형은 판매전력량의 추세와 계절성을 동시에 반영하여 실제 자료의 변동 패턴을 비교적 잘 설명하였다.
# 또한 잔차의 ACF와 PACF에서 대부분의 자기상관계수가 신뢰구간 내에 위치하여 잔차 간 자기상관이 거의 존재하지 않는 것으로 나타났다.
# 따라서 잔차는 백색잡음의 특성을 만족하며, Holt-Winters 승법모형 역시 본 자료에 적합한 모형으로 판단된다.



###########################################################
# 두번째 파트 - 3. Box-Jenkins 모형 
###########################################################

library(forecast)

# ----------------- 1. 원자료 시계열 그래프 -----------------

plot.ts(power_ts,
        main = "Monthly Electricity Sales",
        xlab = "Year",
        ylab = "Electricity Sales")

# 설명
# 시계열자료가 미세하게 증가하는 추세를 보이고 계절성이 있음을 알 수 있다.


# ----------------- 2. 원자료 ACF/PACF 확인 -----------------

acf(power_ts,
    lag.max = 30,
    main = "ACF of Original Series")


pacf(power_ts,
     main = "PACF of Original Series")
# 설명
# 원자료의 ACF와 PACF를 확인한 결과 여러 시차에서 자기상관계수가 신뢰구간을 벗어나는 것으로 나타났다.
# 특히 ACF에서는 12개월과 24개월 부근에서 큰 양의 자기상관이 나타나 자료에 뚜렷한 계절성이 존재하는 것으로 판단된다.
# 또한 PACF에서는 초기 시차에서 큰 자기상관이 나타나고 일부 시차에서도 유의한 값을 보여 시계열 간의 종속성이 존재하는 것으로 나타났다.
# 따라서 원자료는 정상성을 만족하지 않는 비정상 시계열로 판단되며 차분이 필요한 것으로 판단된다.

# ----------------- 3. 1차 차분만 사용  -----------------

diff1power <- diff(power_ts)

plot.ts(diff1power,
        main = "First Differenced Series",
        xlab = "Year",
        ylab = "Differenced Sales")

acf(diff1power,
    main = "ACF of First Differenced Series")

pacf(diff1power,
     main = "PACF of First Differenced Series")

# 설명
# 1차 차분 후 시계열 그래프를 확인한 결과, 원자료에서 나타나던 증가 추세는 대부분 제거된 것으로 나타났다.
# 그러나 ACF 그래프에서 12개월 부근에 큰 양의 자기상관이 나타나 계절성이 여전히 존재하는 것으로 판단된다.
# 또한 PACF에서도 일부 시차에서 자기상관계수가 신뢰구간을 벗어나는 것으로 나타났다.
# 따라서 1차 차분만으로는 정상성을 충분히 확보하지 못한 것으로 판단되며, 추가적인 계절차분이 필요한 것으로 판단된다.

# ----------------- 4. 계절차분만 사용 -----------------

diff12power <- diff(power_ts, lag = 12)

plot.ts(diff12power,
        main = "Seasonally Differenced Series",
        xlab = "Year",
        ylab = "Differenced Sales")

acf(diff12power,
    main = "ACF of Seasonally Differenced Series")

pacf(diff12power,
     main = "PACF of Seasonally Differenced Series")

# 설명
# 12개월 계절차분 후 시계열 그래프를 확인한 결과, 원자료에서 나타나던 계절적 변동은 상당 부분 감소한 것으로 나타났다.
# 또한 ACF 그래프에서 자기상관이 원자료에 비해 감소하였으나 초기 시차에서 여전히 유의한 자기상관이 관찰되었다.
# PACF에서도 일부 시차에서 자기상관계수가 신뢰구간을 벗어나는 것으로 나타났다.
# 따라서 계절차분만으로는 정상성을 충분히 확보하지 못한 것으로 판단되며 추가적인 1차 차분이 필요한 것으로 판단된다.


# ----------------- 5. 1차 차분 + 계절차분 -----------------

diff1_12power <- diff(diff(power_ts, lag = 12))

plot.ts(diff1_12power,
        main = "First and Seasonal Differenced Series",
        xlab = "Year",
        ylab = "Differenced Sales")

acf(diff1_12power,
    main = "ACF of First and Seasonal Differenced Series")

pacf(diff1_12power,
     main = "PACF of First and Seasonal Differenced Series")

# 설명
# 1차 차분과 계절차분을 모두 적용한 결과, 시계열 그래프가 일정한 평균 주변에서 변동하는 형태를 보여 정상성에 가까워진 것으로 나타났다.
# 또한 ACF 그래프에서 대부분의 자기상관계수가 신뢰구간 내에 위치하여 원자료에 비해 자기상관이 크게 감소한 것으로 나타났다.
# PACF에서도 일부 시차를 제외하면 대부분의 값이 신뢰구간 내에 위치하였다.


# 1차 차분과 계절차분을 적용한 결과 대부분의 자기상관이 제거되어
# 정상성이 상당 부분 확보된 것으로 판단하였다.
# 이후 auto.arima()를 이용하여 AIC를 최소로 하는 모형을 선택하고,
# 잔차진단을 통해 최종모형의 적합성을 확인하였다.

# ----------------- 6. auto.arima()를 이용한 모형 식별 -----------------

fit <- auto.arima(power_ts,
                  seasonal = TRUE,
                  stepwise = FALSE,
                  approximation = FALSE)

fit
summary(fit)

# 설명
# auto.arima()를 이용하여 AIC를 최소로 하는 모형을 탐색한 결과,
# ARIMA(0,1,2)(0,1,1)[12] 모형이 최종 모형으로 선택되었다.
# 이는 비계절 차수에서 1차 차분과 MA(2) 모형을 적용하고,
# 계절 차수에서는 12개월 주기의 1차 계절차분과 계절 MA(1) 모형을 적용한 계절형 ARIMA 모형이다..


# ----------------- 7. 모형검진 -----------------

acf(residuals(fit),
    main = "ACF of Residuals")

pacf(residuals(fit),
     main = "PACF of Residuals")

# fitdf = 3 : 추정한 계수 수 (MA 2개 + 계절 MA 1개)만큼 자유도를 뺌
Box.test(residuals(fit),
         lag = 20,
         type = "Ljung-Box",
         fitdf = 3)


# 설명
# 잔차의 ACF 그래프를 확인한 결과, 모든 자기상관계수가 신뢰구간 내에 위치하는 것으로 나타났다.
# 또한 Box-Ljung 검정 결과 p값이 0.05보다 크게 나타나 귀무가설을 기각하지 못하였다.
# (fitdf 없이 계산했을 때 p = 0.6614)
# 따라서 잔차에 유의한 자기상관이 존재하지 않는 것으로 판단되며, 선택된 ARIMA(0,1,2)(0,1,1)[12] 모형은 자료를 적절하게 설명하는 것으로 판단된다.

###########################################################
# 4. 회귀분석 / 평활법 / Box-Jenkins 모형 최종 비교
###########################################################

# 오차지표 계산 함수
get_errors <- function(actual, fitted) {
  e <- actual - fitted
  pe <- (e / actual) * 100
  
  ME <- mean(e, na.rm = TRUE)
  MAE <- mean(abs(e), na.rm = TRUE)
  MSE <- mean(e^2, na.rm = TRUE)
  SDE <- sqrt(sum(e^2, na.rm = TRUE) / (sum(!is.na(e)) - 1))
  MPE <- mean(pe, na.rm = TRUE)
  MAPE <- mean(abs(pe), na.rm = TRUE)
  
  return(c(ME = ME, MAE = MAE, MSE = MSE, SDE = SDE, MPE = MPE, MAPE = MAPE))
}

# 각 모형 오차지표
err_reg <- get_errors(as.numeric(power_ts), as.numeric(fitted(m1)))
err_ses <- get_errors(as.numeric(power_ts), as.numeric(fit_ses$fitted))
err_holt <- get_errors(as.numeric(power_ts), as.numeric(fit_holt$fitted))
err_hw_add <- get_errors(as.numeric(power_ts), as.numeric(fit_hw_add$fitted))
err_hw_mul <- get_errors(as.numeric(power_ts), as.numeric(fit_hw_mul$fitted))
err_bj <- get_errors(as.numeric(power_ts), as.numeric(fitted(fit)))

# 비교표
final_compare <- data.frame(
  Method = c("Regression",
             "SES",
             "Holt",
             "Holt-Winters(Additive)",
             "Holt-Winters(Multiplicative)",
             "Box-Jenkins"),
  rbind(err_reg,
        err_ses,
        err_holt,
        err_hw_add,
        err_hw_mul,
        err_bj)
)

final_compare


# 최종 모형 비교
# 회귀분석, 평활법, Box-Jenkins 모형을 비교하기 위하여
# 2018~2024년 자료에 대한 적합값의 오차(ME, MAE, MSE, SDE, MPE, MAPE)를 산출하였다.
# (학습 자료에 대한 적합 오차이며, 따로 떼어 둔 기간에 대한 예측 오차는 아니다.)
# 비교 결과 Holt-Winters 가법모형이 MAE(782,949.9), MSE(1.105835e+12),
# MAPE(1.7478)로 가장 작은 값을 나타내어 적합 오차가 가장 작았다.
# 특히 평균 절대 백분율 오차가 약 1.75%로 매우 낮게 나타나 실제 판매전력량을 가장 정확하게 설명하는 것으로 판단된다.
# 따라서 본 연구에서는 Holt-Winters 가법모형을 최종 예측모형으로 선택하였다.




# ----------------- 최종모형 예측 그래프 (향후 12개월) -----------------
# 최종모형 : Holt-Winters 가법모형
# 적합 오차 비교 결과 MAE, MSE, MAPE가 가장 작게 나타나 최종모형으로 선택하였다.

final_forecast <- forecast(fit_hw_add, h = 12)

final_forecast

plot(final_forecast,
     main = "Forecast of Monthly Electricity Sales",
     xlab = "Year",
     ylab = "Electricity Sales")
# 설명
# 최종모형으로 선택된 Holt-Winters 가법모형을 이용하여 향후 12개월의 판매전력량을 예측하였다.
# 예측 결과 과거 자료에서 나타난 계절적 패턴이 앞으로도 지속되는 것으로 나타났다.
# 또한 전체적으로 판매전력량은 현재 수준을 유지하면서 계절에 따라 반복적인 증감이 나타날 것으로 예측되었다.
# 예측구간은 시간이 지날수록 점차 넓어지는 모습을 보였으며, 이는 미래 시점으로 갈수록 예측의 불확실성이 증가함을 의미한다.
