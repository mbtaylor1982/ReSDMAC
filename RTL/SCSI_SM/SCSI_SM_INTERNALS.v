//ReSDMAC © 2024 by Michael Taylor is licensed under Creative Commons Attribution-ShareAlike 4.0 International. To view a copy of this license, visit https://creativecommons.org/licenses/by-sa/4.0/

module SCSI_SM_INTERNALS(

    input CLK,              //CLK
    input nRESET,           //Active low reset

    input BOEQ3,            //Asserted when transfering Byte 3 (byte offset = 3)
    input CCPUREQ,          //Request CPU access to SCSI registers.
    input CDREQ_,           //Data transfer request from SCSI IC.
    input CDSACK_,          //DSACK feedback for cycle termination
    input DMADIR,           //Control Direction Of DMA transfer.
    input FIFOEMPTY,        //FIFOFULL flag
    input FIFOFULL,         //FIFOEMPTY flag
    input RDFIFO_o,         //Request to Increment FIFO counter (when this becomes invalid, then the increment was done)
    input RIFIFO_o,         //Request to Decrement FIFO counter (when this becomes invalid, then the decrement was done)
    input RW,               //CPU RW signal

    output reg CPU2S,       //Indicate CPU to SCSI Transfer
    output reg DACK,        //SCSI IC Data request Acknowledge
    output reg F2S,         //Indicate FIFO to SCSI Transfer
    output reg INCBO,       //Increment FIFO Byte Pointer
    output reg INCNI,       //Increment FIFO Next In Pointer
    output reg INCNO,       //Increement FIFO Next Out Pointer
    output reg RDFIFO,      //Request to decrement FIFO counter (out to CPU state machine)
    output reg RE,          //Read indicator to SCSI IC
    output reg RIFIFO,      //Request to Increment FIFO counter (out to CPU state machine)
    output reg S2CPU,       //Indicate SCSI to CPU Transfer
    output reg S2F,         //Indicate SCSI to FIFO Transfer
    output reg SCSI_CS,     //Chip Select for SCSI IC
    output reg WE,          //Write indicator to SCSI IC
    output reg SET_DSACK    //Signal cycle termination for C2S & S2C

);

localparam [4:0]
    IDLE_DMA_RD = 0,  // Idle state / start of DMA read
    CPU_SELECT  = 11, // Full select setup cycle before register strobe.
    CPUREQ      = 8,  // Idle state / start of CPU <-> SCSI transfer
    IDLE_DMA_WR = 16, // Idle state / start of DMA write

    //CPU to SCSI States
    C2S_1   = 17,
    C2S_2   = 26,
    C2S_3   = 6,
    C2S_4   = 22,
    C2S_5   = 14,

    //FIFO to SCSI States
    F2S_0   = 15, // Strobe starts after the DMA select setup cycle.
    F2S_1   = 28,
    F2S_2   = 2,
    F2S_3   = 18,
    F2S_4   = 1,

    //SCSI to CPU States
    S2C_1   = 10,
    S2C_2   = 30,
    S2C_3   = 3,
    S2C_4   = 19,
    S2C_5   = 9,
    S2C_6   = 25,
    S2C_7   = 7,  // Hold returned data until the CPU releases the cycle.

    //SCSI to FIFO States
    S2F_0   = 13,
    S2F_WAIT = 21, // Additional read access/capture margin.
    S2F_1   = 24,
    S2F_2   = 4,
    S2F_3   = 20,
    S2F_4   = 12,
    S2F_5   = 5;  // Recovery after the extended read strobe.

reg [4:0] state_reg;

wire START_S2F = (~CDREQ_ & ~FIFOFULL & DMADIR & ~CCPUREQ & ~RIFIFO_o);
wire START_F2S = (~CDREQ_ & ~FIFOEMPTY & ~DMADIR & ~CCPUREQ & ~RDFIFO_o);
wire START_DMA_WR = (~DMADIR & ~CCPUREQ);
wire START_DMA_RD = (DMADIR & ~CCPUREQ);

always @(posedge CLK or negedge nRESET)
begin
    if (~nRESET) begin
        state_reg <= IDLE_DMA_RD;
    end
	else begin
        case (state_reg)
            IDLE_DMA_RD: begin
                casex({START_S2F, CCPUREQ, START_DMA_WR})
                    3'b100  : state_reg <= S2F_0;
                    3'bx1x  : state_reg <= CPU_SELECT;
                    3'bxx1  : state_reg <= IDLE_DMA_WR;
                    default : state_reg <= IDLE_DMA_RD;
                endcase
            end
            IDLE_DMA_WR: begin
                casex ({START_F2S, CCPUREQ, START_DMA_RD})
                    3'b100  : state_reg <= F2S_0;
                    3'bx1x  : state_reg <= CPU_SELECT;
                    3'bxx1  : state_reg <= IDLE_DMA_RD;
                    default : state_reg <= IDLE_DMA_RD;
                endcase
            end
            CPU_SELECT: state_reg <= CPUREQ;
            CPUREQ: state_reg <= RW ? S2C_1 : C2S_1;

            //CPU to SCSI
            C2S_1: state_reg <= C2S_2;
            C2S_2: state_reg <= C2S_3;
            C2S_3: state_reg <= C2S_4;
            C2S_4: state_reg <= C2S_5;
            C2S_5: state_reg <= CDSACK_ ? IDLE_DMA_RD : C2S_5;

           //SCSI to CPU
            S2C_1: state_reg <= S2C_2;
            S2C_2: state_reg <= S2C_3;
            S2C_3: state_reg <= S2C_4;
            S2C_4: state_reg <= S2C_5;
            S2C_5: state_reg <= S2C_6;
            S2C_6: state_reg <= S2C_7;
            S2C_7: state_reg <= CDSACK_ ? IDLE_DMA_RD : S2C_7;

            //FIFO to SCSI
            F2S_0: state_reg <= F2S_1;
            F2S_1: state_reg <= F2S_2;
            F2S_2: state_reg <= F2S_3;
            F2S_3: state_reg <= F2S_4;
            F2S_4: state_reg <= IDLE_DMA_WR;

            //SCSI to FIFO
            S2F_0: state_reg <= S2F_1;
            S2F_1: state_reg <= S2F_2;
            S2F_2: state_reg <= S2F_WAIT;
            S2F_WAIT: state_reg <= S2F_3;
            S2F_3: state_reg <= S2F_4;
            // Preserve at least three idle clocks between read strobes,
            // including when WD reasserts DREQ at its earliest legal time.
            S2F_4: state_reg <= S2F_5;
            S2F_5: state_reg <= IDLE_DMA_RD;

        endcase
	end

end

always @(*)
begin
    CPU2S       <= 1'b0;
    DACK        <= 1'b0;
    F2S         <= 1'b0;
    INCBO       <= 1'b0;
    INCNI       <= 1'b0;
    INCNO       <= 1'b0;
    RDFIFO      <= 1'b0;
    RE          <= 1'b0;
    RIFIFO      <= 1'b0;
    S2CPU       <= 1'b0;
    S2F         <= 1'b0;
    SCSI_CS     <= 1'b0;
    WE          <= 1'b0;
    SET_DSACK   <= 1'b0;

    case (state_reg)
        IDLE_DMA_RD: begin
            if (START_S2F) begin
                DACK <= 1'b1;
                S2F  <= 1'b1;
            end
        end
        IDLE_DMA_WR: begin
            if (START_F2S) begin
                DACK <= 1'b1;
                F2S  <= 1'b1;
            end
        end
        CPU_SELECT: begin
            SCSI_CS <= 1'b1;
        end
        CPUREQ: begin
            SCSI_CS     <= 1'b1;
            if (RW) begin
                RE      <= 1'b1;
                S2CPU   <= 1'b1;
            end
            else begin
                WE      <= 1'b1;
                CPU2S   <= 1'b1;
            end
        end

        //CPU to SCSI
        C2S_1: begin
            SCSI_CS     <= 1'b1;
            CPU2S       <= 1'b1;
            WE          <= 1'b1;
        end
        C2S_2: begin
            SCSI_CS     <= 1'b1;
            CPU2S       <= 1'b1;
            WE          <= 1'b1;
        end
        C2S_3: begin
            // Four clocks give WE margin above the WD's 120 ns minimum.
            SCSI_CS     <= 1'b1;
            CPU2S       <= 1'b1;
            WE          <= 1'b1;
        end
        C2S_4: begin
            // Keep data selected while WE rises, then acknowledge the CPU.
            SCSI_CS     <= 1'b1;
            CPU2S       <= 1'b1;
            SET_DSACK   <= 1'b1;
        end

        //FIFO to SCSI
        F2S_0, F2S_1: begin
            WE          <= 1'b1;
            F2S         <= 1'b1;
            DACK        <= 1'b1;
        end
        F2S_2: begin
            F2S         <= 1'b1;
        end
        F2S_3: begin
            F2S         <= 1'b1;
            INCBO       <= 1'b1;
            if (BOEQ3) begin
                INCNO   <= 1'b1;
                RDFIFO  <= 1'b1;
            end
        end

        //SCSI to CPU
        S2C_1: begin
            RE          <= 1'b1;
            S2CPU       <= 1'b1;
            SCSI_CS     <= 1'b1;
        end
        S2C_2: begin
            RE          <= 1'b1;
            S2CPU       <= 1'b1;
            SCSI_CS     <= 1'b1;
        end
        S2C_3: begin
            RE          <= 1'b1;
            S2CPU       <= 1'b1;
            SCSI_CS     <= 1'b1;
        end
        S2C_4: begin
            RE          <= 1'b1;
            S2CPU       <= 1'b1;
            SCSI_CS     <= 1'b1;
        end
        S2C_5: begin
            // Keep the register read active through the additional capture
            // window for WD access plus FPGA and board propagation delays.
            RE          <= 1'b1;
            S2CPU       <= 1'b1;
            SCSI_CS     <= 1'b1;
        end
        S2C_6: begin
            RE          <= 1'b1;
            SCSI_CS     <= 1'b1;
            S2CPU       <= 1'b1;
            SET_DSACK   <= 1'b1;
        end
        S2C_7: begin
            S2CPU       <= 1'b1;
        end

        //SCSI to FIFO
        S2F_0, S2F_1: begin
            RE          <= 1'b1;
            S2F         <= 1'b1;
            DACK        <= 1'b1;
        end
        S2F_2, S2F_WAIT: begin
            // Four clocks include margin for loaded FPGA and board paths.
            // Keep DACK active; final FIFO capture precedes pointer advance.
            RE          <= 1'b1;
            DACK        <= 1'b1;
            S2F         <= 1'b1;
        end
        S2F_3: begin
            INCBO       <= 1'b1;
            S2F         <= 1'b1;
            if (BOEQ3) begin
                INCNI   <= 1'b1;
                RIFIFO  <= 1'b1;
            end
        end
    endcase
end

endmodule
