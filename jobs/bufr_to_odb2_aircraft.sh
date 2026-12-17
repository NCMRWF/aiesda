#!/bin/bash
runstart=`date +%s`
SELF=$(realpath ${0})
export PKGHOME=${SELF%/jobs/*}
export PKG_NAME=${PKGHOME##*/}
export JOBDIR="${PKGHOME}/jobs"
export SRPTDIR="${PKGHOME}/scripts"
export obsname="aircraft"
if [ ${USER} == "umprod" ]; then 
export QUEUE_MAMU="serial"
export QMAXCOUNT=50
else
export QUEUE_MAMU="serial1"
export QMAXCOUNT=50
fi

export BUFRSORCDIR="/home/gfsprod/data"
export SCRATCH="${TMPDIR}/obstore"
export WRKDIR=${WRKDIR:-${SCRATCH}/work/${obsname}}
export LOGDIR=${LOGDIR:-${SCRATCH}/log/${obsname}}
export EXEDIR=${EXEDIR:-${WRKDIR}/exec}
export WRKHDRDIR=${WRKHDRDIR:-${HOMEDIR}/hdr}
export NMLDIR=${NMLDIR:-${HOMEDIR}/nml}


#################################################################################
module load pbs
module load craype-broadwell
module load cray-snplauncher
#################################################################################
while test $# -gt 0; do
echo $1 $2
        case "$1" in
		-c|--compile)	${JOBDIR}/compile_opps_${obsname}.sh ; shift;;
                -d|--date)      shift; DATE_TIME=$(date -d "$1" +"%Y%m%d %H:%M") ; shift;;
                -h|--help)      helpdesk; shift;;
		-t|--windowth)	shift;export WNDWHALF=$1; shift;;
		-s|--source)	shift;export DATASRC=$1; shift;;
                *)              ARGS="${ARGS} $1"; shift;;
        esac
done
#################################################################################
set -x

if [ -z ${DATE_TIME} ]; then 
if [ ! -z ${CYLC_TASK_CYCLE_POINT} ]; then
PDY=$(rose date -c --print-format=%Y%m%d $CYLC_TASK_CYCLE_POINT)
CYC=$(rose date -c --print-format=%H $CYLC_TASK_CYCLE_POINT)
else
PDY=${PDY:-$(date -d "1 day ago" +%Y%m%d)}
CYC=${CYC:-"00"}
fi
DATE_TIME=$(date -d "${PDY} ${CYC}" +"%Y%m%d %H:%M"); 
else
export PDY=${PDY:-$(date --date="${DATE_TIME}" +%Y%m%d)}
export CYC=${CYC:-$(date --date="${DATE_TIME}" +%H)}
fi
if [ -z ${WNDWHALF} ]; then WNDWHALF=3; fi
RDATE=$(date --date=${PDY} +%d%m%Y)

MINUTES_WINDOW_HALF=$(echo "(${WNDWHALF} * 60) - 1" | bc -l)
START_TIME=$(date -d "${DATE_TIME} ${MINUTES_WINDOW_HALF} minutes ago" +"%Y%m%d %H:%M")
END_TIME=$(date -d "${DATE_TIME} ${MINUTES_WINDOW_HALF} minutes" +"%Y%m%d %H:%M")
echo ${START_TIME} ${END_TIME}

curtime=$(date -d "${START_TIME}" +"%Y%m%d%H%M")
endtime=$(date -d "${END_TIME}" +"%Y%m%d%H%M")
echo ${curtime} ${endtime}
#################################################################################

export LOGOUTFILE=${LOGDIR}/${obsname}.log
if [ ! -d ${LOGDIR} ]; then mkdir -p ${LOGDIR}; fi
#exec &> >(tee -a ${LOGOUTFILE} >&1 )
#################################################################################
export WRKBUFRDIR=${WRKBUFRDIR:-${WRKDIR}/${PDY}/${CYC}/workdir_bufr}
if [ ! -d ${WRKDIR} ]; then mkdir -p ${WRKDIR} ; fi
#################################################################################

  echo "$CYC -  ${PDY} - $Hour"

#################################################################################
export idate=${PDY}
export PPDY=${PDY}
export PDY=${PDY}
export CYC=$CYC
export HR=$CYC
###################################################
### Obstore preperation
###################################################
subnam=${obsname}
export WRK_OBSTORE=${WRKDIR}/${PDY}/${CYC}/workdir_obstore_${subnam}
export OUTDIR=${OUTDIR:-${SCRATCH}/output/${obsname}${DataSorcKey}_${PDY}_${CYC}}
if [ ! -d ${WRK_OBSTORE} ]; then mkdir -p ${WRK_OBSTORE}; fi
if [ ! -d ${OUTDIR} ]; then mkdir -p ${OUTDIR}; fi
export obsgroup="$(grep "obsgroup" ${NMLDIR}/keys_${subnam}.nml | awk '{print $2}' )"
#export gdasname="$(grep "gdasname" ${NMLDIR}/keys_${subnam}.nml | awk '{print $2}' )"
#export bufrmtyp="$(grep "bufrmtyp" ${NMLDIR}/keys_${subnam}.nml | awk '{print $2}' )"
export obsubtyp="$(grep "obsubtyp" ${NMLDIR}/keys_${subnam}.nml | awk '{print $2}' )"
export elemcnt="$(grep "elemcnt" ${NMLDIR}/keys_${subnam}.nml | awk '{print $2}' )"
export OBSTORE="$(grep "OBSTORE" ${NMLDIR}/keys_${subnam}.nml | awk '{print $2}' )"
export HDRFILE="$(grep "HDRFILE" ${NMLDIR}/keys_${subnam}.nml | awk '{print $2}' )"
export Metdbsubtype="$(grep "Metdbsubtype" ${NMLDIR}/keys_${subnam}.nml | awk '{print $2}' )"
export nelecols=$elemcnt
######################################################

export DATASRC=${DATASRC:-"gdas"}
export DATASTR=${DATASTR:-"aircar aircft"}
export PRGSRPT=${PRGSRPT:-"${SRPTDIR}/bufr_to_odb.py"}
export JOBSRPT="${JOBDIR}/generate_odb2.sh"

${JOBSRPT} aircraft
