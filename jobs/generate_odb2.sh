
export TESTJOB="$(basename "${BASH_SOURCE[0]}")"
export JOBSDIR="$(dirname "$(realpath "${BASH_SOURCE[0]}")")"
export PKGHOME="$(dirname ${JOBSDIR})"
export TESTDIR="${HOME}/research/aiesda/test"
export SRPTDIR="${PKGHOME}/scripts"
export WRKDIR="${TESTDIR}"
echo ${TESTDIR}

module purge
module load python/3.12.5
module load pyodc/1.6.0
module load eccodes/2.41.0/openmpi/5.0.3/gcc/8.5 
module load odbserver/0.16.2/intel/2020.4.304

which python


export GTSHOME="/scratch/ncmrwf/prod/data/nwdata/gts"
export OBSTYPE=${1}
export PDY=${2:-$(date +%Y%m%d| tr -d ' \t\n')}
export CYC=${3:-"00"}
export T1T2STR=""
export OFFSETHR="3"
export BUFRFILE="${TESTDIR}/infilelst"
export FILEPRFX="mix_test"
export PRGSRPT="${SRPTDIR}/bufr_to_odb.py"
echo "${PRGSRPT}"
python ${PRGSRPT} 

