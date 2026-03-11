* TUS do files
use "tus106PER.dta",clear // load data
gen hhid= FSU_Serial_No+ Sample_HH_No
gen pid= FSU_Serial_No+ Sample_HH_No+ Person_Serial_No
order hhid pid
foreach i in hhid pid Marital_Status Gender Unpaid_Paid_Status Sector Major_Activity_Flag Multiple_Activity_Flag Simultaneous_Activity_Flag  {
    destring `i', replace
}

order hhid pid
format pid %10.0f

* label gender
label define sex 1 "Male" 2 "Female" 3 "Trans"
label values Gender sex
label define flag_Act 1 "Yes" 2 "No"
label values Multiple_Activity_Flag flag_Act
label define major 1 "Major" 2 "Minor"
label values Major_Activity_Flag major

* Some processing
sort pid Activity_Serial_No

** Label Broad Activities
gen act_group= substr(Activity_Code_3Digit,1,1)
destring act_group,replace
label define actgrp_lbl ///
    1 "Employment and related activities" ///
    2 "Production of goods for own final use" ///
    3 "Unpaid domestic services for household and family members" ///
    4 "Unpaid caregiving services for household and family members" ///
    5 "Unpaid volunteer, trainee and other unpaid work" ///
    6 "Learning" ///
    7 "Socializing and communication, community participation and religious practice" ///
    8 "Culture, leisure, mass media and sports practices" ///
    9 "Self-care and maintenance"

label values act_group actgrp_lbl

* label marital status
label define mariage ///
    1 "Never Married" ///
	2 "Currently Married" ///
	3 "Widowed" ///
	4 "Divorsed" 
label values marital_status mariage

* Generate Weight
gen weight = MULT/100

* Time
gen start_min = clock(Time_From, "hm") / 60000
gen end_min = clock(Time_To, "hm") / 60000
gen end_min_adj = end_min
replace end_min_adj = end_min + 1440 if end_min <= start_min
gen duration_min = end_min_adj - start_min

* make valid time slots
gen valid_episode = !missing(start_min, end_min_adj)

* number of slots in an activity episode
gen nslots = duration_min / 30 if valid_episode


* Expand slots to 30 minute durations
expand nslots

* create slot ids
bysort pid Activity_Serial_No: gen slot_idx = _n - 1

* generate start time and end time for each 30 minute slots
gen slot_min_start = start_min + slot_idx*30

* Identify number of simultaneous activities in each slot
bysort pid slot_min_start: gen number_simul = _N if valid_episode
replace number_simul = 1 if missing(number_simul) | !valid_episode

* Adjust slot minutes based on number of simultaneous activities
gen slot_minutes_adj = 30
replace slot_minutes_adj = 30/number_simul if number_simul > 1 & valid_episode
replace slot_minutes_adj = 0 if !valid_episode


/******************************************/
*******Calculations***********************

* create person time for broad activity group
bysort pid act_group: egen person_time_act = total(slot_minutes_adj)
bysort pid act_group: gen tag_act = (_n == 1)

* Average time per participant
table act_group Gender ///
    if tag_act == 1 ///
    & Age >= 6 ///
    & inlist(Gender,1,2) [pw=weight], ///
    statistic(mean person_time_act)
	
/***********************************/


*## Calculate Time Poverty***
*table act_group (gender marital_status)  [pw=weight], statistic(mean time_poor_TA_abs ) nformat(%5.2f)
