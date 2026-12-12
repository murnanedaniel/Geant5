      PROGRAM G5REPLAY
C     Replays recorded real-emission calls (NFKSPROCESS, G, P, WGT) in
C     their order, from a fresh process state. Writes the new results
C     as stream records, counts results that differ from the recorded
C     ones in any bit, and prints the time of the calls.
      IMPLICIT NONE
      INCLUDE 'nexternal.inc'
      INTEGER NFKSPROCESS
      COMMON/C_NFKSPROCESS/NFKSPROCESS
      DOUBLE PRECISION G
      COMMON/STRONG/ G
      DOUBLE PRECISION P(0:3,NEXTERNAL), WREC, W
      INTEGER N, NDIFF, IOS, NREP, K
      INTEGER*8 C0, C1, CR
      DOUBLE PRECISION T
      CHARACTER*512 FIN, FOUT, AREP
      CALL GET_COMMAND_ARGUMENT(1, FIN)
      CALL GET_COMMAND_ARGUMENT(2, FOUT)
      CALL GET_COMMAND_ARGUMENT(3, AREP)
      READ(AREP,*) NREP
      CALL SETPARA('param_card.dat')
      OPEN(10, FILE=FIN, ACCESS='STREAM', FORM='UNFORMATTED',
     $  STATUS='OLD')
      OPEN(11, FILE=FOUT, ACCESS='STREAM', FORM='UNFORMATTED',
     $  STATUS='REPLACE')
      N=0
      NDIFF=0
      T=0D0
      DO
        READ(10, IOSTAT=IOS) NFKSPROCESS, G, P, WREC
        IF (IOS.NE.0) EXIT
        CALL UPDATE_AS_PARAM()
        CALL SYSTEM_CLOCK(C0, CR)
        DO K=1,NREP
          CALL SMATRIX_REAL(P, W)
        ENDDO
        CALL SYSTEM_CLOCK(C1)
        T=T+DBLE(C1-C0)/DBLE(CR)
        WRITE(11) W
        N=N+1
        IF (TRANSFER(W, 1_8).NE.TRANSFER(WREC, 1_8)) NDIFF=NDIFF+1
      ENDDO
      WRITE(*,'(A,I8,A,I8,A,ES12.4,A)') 'calls ', N, ' differing ',
     $  NDIFF, ' time per call ', T/DBLE(N*NREP), ' s'
      CALL G5HR_REPORT1()
      CALL G5HR_REPORT2()
      CALL G5HR_REPORT3()
      CALL G5HR_REPORT4()
      CALL G5HR_REPORT5()
      CALL G5HR_REPORT6()
      END
