
export JOBSRPT="$(basename "${BASH_SOURCE[0]}")"
export JOBSDIR="$(dirname "$(realpath "${BASH_SOURCE[0]}")")"
export PKGHOME="$(dirname ${JOBSDIR})"
export OUTPDIR="${HOME}/research/aiesda/output"
export SRPTDIR="${PKGHOME}/scripts"
export WRKDIR="${OUTPDIR}"

module purge
module load python/3.12.5
module load pyodc/1.6.0
module load eccodes/2.41.0/openmpi/5.0.3/gcc/8.5 
module load odbserver/0.16.2/intel/2020.4.304
module load ncep-lib/ncep-bufr/12.2.0_python_enable

#export PATH=/home/SOURCE_CODE/libraries/ncepbufr/NCEPLIBS-bufr-12.2.0/install/bin:$PATH
#export LD_LIBRARY_PATH=/home/SOURCE_CODE/libraries/ncepbufr/NCEPLIBS-bufr-12.2.0/install/lib:$LD_LIBRARY_PATH
#export INCLUDE=/home/SOURCE_CODE/libraries/ncepbufr/NCEPLIBS-bufr-12.2.0/install/include:$INCLUDE
#export PYTHONPATH=/home/SOURCE_CODE/libraries/ncepbufr/NCEPLIBS-bufr-12.2.0/install/lib64/python3.12/site-packages:$PYTHONPATH

#A /home/SOURCE_CODE/libraries/ncepbufr/NCEPLIBS-bufr-12.2.0/install

which python
python --version

export OBSTYPE=${1}
export PDY=${PDY:-$(date +%Y%m%d| tr -d ' \t\n')}
export CYC=${CYC:-"00"}
export T1T2STR=""
export OFFSETHR="3"
export BUFRFILE="${TESTDIR}/infilelst"
export FILEPRFX="mix_test"
export PRGSRPT=${PRGSRPT:-"${SRPTDIR}/bufr_to_odb.py"}
echo "${PRGSRPT}"
python ${PRGSRPT} 

