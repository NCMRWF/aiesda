import os
import sys

# Ensure custom package libraries are imported correctly
CURR_PATH = os.path.dirname(os.path.abspath(__file__))
PKGHOME = os.path.dirname(CURR_PATH)
OBSLIB = os.environ.get("OBSLIB", os.path.join(PKGHOME, "pylib"))
OBSNML = os.environ.get("OBSNML", os.path.join(PKGHOME, "nml"))

if OBSLIB not in sys.path:
    sys.path.append(OBSLIB)

import ecbufr
import obslib
import obsmod
import obscodc
import numpy
import pandas
import pyodc



if __name__ == "__main__":
    obsname = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("OBSTYPE")
    pdy = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("PDY",obsmod.today())
    cyc = sys.argv[3] if len(sys.argv) > 3 else os.environ.get("CYC","00")
    gtshome = sys.argv[4] if len(sys.argv) > 4 else os.environ.get("GTSHOME")
    wrkdir = sys.argv[5] if len(sys.argv) > 5 else os.environ.get("WRKDIR")
    offset = sys.argv[6] if len(sys.argv) > 6 else os.environ.get("OFFSETHR","3")
    fldrlst = sys.argv[7] if len(sys.argv) > 7 else None
    outfileprefix = sys.argv[8] if len(sys.argv) > 8 else None


    #bufr_filepath = os.getenv("BUFRFILE")
    odb_filepath = wrkdir

    print(gtshome)
    print(wrkdir)
    print(odb_filepath)

    if not obsname or not wrkdir or not gtshome:
        print(
            "Error: OBSTYPE, WRKDIR and GTSHOME environment variables are essential."
        )
        sys.exit(1)
    # 1. Header Inspection (Diagnostic)
    #try:
    #    ecbufr.get_bufr_subtype_elements(bufr_filepath)
    #except Exception as e:
    #    print(f"Inspection note: {e}")

    # 2. Main Execution (BUFR -> ODB Conversion)
    print("insise main script")
    generated_odb = obscodc.convert_bufr_to_odb(
        wrkdir, pdy, cyc, offset, gtshome, obsname=obsname, fldrlst=fldrlst, odb_filepath=odb_filepath, outfileprefix=outfileprefix
    )
    # 3. Read back generated ODB file for verification
    if generated_odb:
        obscodc.read_and_verify_odb(generated_odb)

    print(odb_filepath)
