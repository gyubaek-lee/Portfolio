/************************************************************
 최종 코드
 1) 결측치 여부 확인
 2) 질병코드 3자리 + wide 변환
 3) 연령, 성별 붙이기
 4) bnc의 지역(SIDO), 보험료(CTRB_Q10) -> long에 연도 기준 반영
 5) bnd의 사망 여부(0/1), 사망 연도 -> long, wide 둘 다 반영
 6) long의 마지막 행에만 death=1, sick3="DEATH", death_year 반영
 7) wide에도 death 반영


/*나이 계산 (교육용 표본연구DB 사용자 5 페이지  참고):  대상자의 출생년도로 연령산출시 ‘기준년도’-‘출생년도’계산 ,
2006년 기준 85세 해당(1921년 및 그 이전 출생자)자의 출생년도는 ‘1921LE’로 표기*/





/*wide: 첫 방문일 기준으로 age 계산
  long: 각 행의 MDCARE_STRT_DT 기준으로 age 계산
  death: 사망자는 마지막 행만 1, 그 전까지는 0, 마지막 질병코드는 DEATH로 처리 */
/************************************************************/

LIBNAME aaa "C:\data";

/********** 1) 결측값 확인 **********/

/*m20*/
PROC FREQ DATA=aaa.Nsc2_edu_m20;
TABLES SICK_SYM1 MDCARE_STRT_DT / MISSING;
RUN;
/*결측치 없음*/

/*bnd*/
PROC FREQ DATA=aaa.nsc2_edu_bnd;
TABLES BTH_YYYY / MISSING;
RUN;
/*결측치 없음*/

/*bnc*/
PROC FREQ DATA=aaa.nsc2_edu_bnc;
TABLES SEX / MISSING;
RUN;
/*결측치 없음*/


/********** 2) 질병코드 3자리 + wide 변환 **********/

/***newdata 생성 ****/
PROC SQL;
CREATE TABLE newdata AS
SELECT RN_INDI,
       SUBSTR(SICK_SYM1,1,3) AS sick3,
       MDCARE_STRT_DT,
       YEAR(INPUT(MDCARE_STRT_DT, YYMMDD8.)) AS visit_year
FROM aaa.Nsc2_edu_m20;
QUIT;

/***사람별 날짜별로 정렬*****/
/**같은 사람끼리 묶기, 사람 안에서 진료 날짜 순으로 정렬**/
PROC SORT DATA=newdata;
BY RN_INDI MDCARE_STRT_DT;
RUN;

/**사람별 질병 순번 만들기**/
DATA long2;
SET newdata;
BY RN_INDI;
RETAIN num;
IF FIRST.RN_INDI THEN num=1;
ELSE num+1;
RUN;

/* 한 개인의 최대 질병 기록 수 확인 */
PROC SQL;
SELECT MAX(num) AS max_disease
FROM long2;
QUIT;

/**long -> wide로 변환 **/
PROC TRANSPOSE DATA=long2 OUT=wide(drop=_NAME_) PREFIX=sick;
BY RN_INDI;
ID num;
VAR sick3;
RUN;

/******************************wide 데이터인지 보기 ************************************/
PROC PRINT DATA=wide;
WHERE sick561 IS NOT MISSING;
RUN;

/*날짜 다시 붙이기 */
PROC SQL;
CREATE TABLE first_visit AS
SELECT RN_INDI,
       MIN(MDCARE_STRT_DT) AS MDCARE_STRT_DT
FROM newdata
GROUP BY RN_INDI;
QUIT;


/********** 3) 연령, 성별 붙이기 **********/
PROC SORT DATA=aaa.nsc2_edu_bnd OUT=bnd1 NODUPKEY;
BY RN_INDI;
RUN;

PROC SORT DATA=aaa.nsc2_edu_bnc OUT=bnc1 NODUPKEY;
BY RN_INDI STD_YYYY;
RUN;

/* 성별은 개인별 1개만 남기기 */
PROC SORT DATA=aaa.nsc2_edu_bnc OUT=sex1 NODUPKEY;
BY RN_INDI;
RUN;

/***사망 여부, 사망연도 정리***/
DATA bnd2;
SET bnd1;
LENGTH birth_year 8 death 8 death_year 8;

IF BTH_YYYY = '1921LE' THEN birth_year = 1921;
ELSE birth_year = INPUT(BTH_YYYY, 4.);

IF MISSING(DTH_YYYY) THEN DO;
    death = 0;
    death_year = .;
END;
ELSE DO;
    death = 1;
    death_year = INPUT(DTH_YYYY, 4.);
END;
RUN;

/***성별과 연령 붙이기***/
PROC SQL;
CREATE TABLE final AS
SELECT a.*,
       c.SEX,
       CASE
           WHEN b.birth_year IS NOT MISSING
           THEN YEAR(INPUT(d.MDCARE_STRT_DT, YYMMDD8.)) - b.birth_year
           ELSE .
       END AS age,
       b.death,
       b.death_year
FROM wide a
LEFT JOIN bnd2 b
     ON a.RN_INDI = b.RN_INDI
LEFT JOIN sex1 c
     ON a.RN_INDI = c.RN_INDI
LEFT JOIN first_visit d
     ON a.RN_INDI = d.RN_INDI;
QUIT;

/**RN_INDI SEX AGE 순으로 정리 **/
DATA final;
    RETAIN RN_INDI SEX AGE death death_year;
    SET final;
RUN;


/*** long 데이터에도 성별과 연령 붙이기 ***/
PROC SQL;
CREATE TABLE long_final AS
SELECT a.RN_INDI,
       a.MDCARE_STRT_DT,
       s.SEX,
       CASE
           WHEN b.birth_year IS NOT MISSING
           THEN a.visit_year - b.birth_year
           ELSE .
       END AS AGE,
       y.SIDO,
       y.CTRB_Q10,
       a.sick3,
       b.death,
       b.death_year
FROM newdata a
LEFT JOIN bnd2 b
     ON a.RN_INDI = b.RN_INDI
LEFT JOIN sex1 s
     ON a.RN_INDI = s.RN_INDI
LEFT JOIN bnc1 y
     ON a.RN_INDI = y.RN_INDI
    AND a.visit_year = INPUT(y.STD_YYYY, 4.)
ORDER BY a.RN_INDI, a.MDCARE_STRT_DT;
QUIT;

/**RN_INDI MDCARE_STRT_DT SEX AGE SIDO CTRB_Q10 sick3 death death_year 순으로 정리 **/
DATA long_final;
    RETAIN RN_INDI MDCARE_STRT_DT SEX AGE SIDO CTRB_Q10 sick3 death death_year;
    SET long_final;
RUN;


/********** death 변수 추가 **********/

/* 정렬 */
PROC SORT DATA=long_final;
BY RN_INDI MDCARE_STRT_DT;
RUN;

/* death 처리 */
DATA long_final2;
SET long_final;
BY RN_INDI MDCARE_STRT_DT;

LENGTH sick3 $5;

IF death = 1 THEN DO;
    IF LAST.RN_INDI THEN DO;
        death = 1;
        sick3 = "DEATH";
        /* death_year는 원래 값 유지 */
    END;
    ELSE DO;
        death = 0;
        death_year = .;
    END;
END;
ELSE DO;
    death = 0;
    death_year = .;
END;
RUN;

/**RN_INDI MDCARE_STRT_DT SEX AGE SIDO CTRB_Q10 sick3 death death_year 순으로 정리 **/
DATA long_final2;
    RETAIN RN_INDI MDCARE_STRT_DT SEX AGE SIDO CTRB_Q10 sick3 death death_year;
    SET long_final2;
RUN;


/* wide에도 death 붙이기 */
DATA wide_final2;
    SET final;
    ARRAY s(*) $ sick1-sick561;

    IF death = 1 THEN DO;
        DO i = 1 TO DIM(s);
            IF MISSING(s(i)) THEN DO;
                s(i) = "DEATH";
                LEAVE;
            END;
        END;
    END;

    DROP i;
RUN;

DATA wide_final2;
    RETAIN RN_INDI SEX AGE death death_year;
    SET wide_final2;
RUN;


/****sas 테이블 저장 *****/
/* wide 저장 */
DATA aaa.wide_final;
    SET wide_final2;
RUN;

PROC EXPORT DATA=wide_final2
    OUTFILE="C:\data\wide_final.csv"
    DBMS=CSV
    REPLACE;
RUN;

/* long 저장 */
DATA aaa.long_final;
    SET long_final2;
RUN;

PROC EXPORT DATA=long_final2
    OUTFILE="C:\data\long_final.csv"
    DBMS=CSV
    REPLACE;
RUN;


