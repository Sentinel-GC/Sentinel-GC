


import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import java.io.*;
import java.util.*;
public class SwitchList extends GhidraScript {
    public void run() throws Exception {
        String[] a = getScriptArgs();
        try (PrintWriter w = new PrintWriter(new FileWriter(a[0]))) {
            InstructionIterator it = currentProgram.getListing().getInstructions(true);
            while (it.hasNext()) {
                Instruction ins = it.next();
                if (!ins.getFlowType().isComputed() || !ins.getFlowType().isJump() || ins.getFlowType().isCall()) continue;
                TreeSet<Long> t = new TreeSet<>();
                for (Address d : ins.getFlows()) t.add(d.getOffset());
                StringBuilder sb = new StringBuilder();
                sb.append(Long.toHexString(ins.getAddress().getOffset())).append(' ').append(t.size());
                for (Long x : t) sb.append(' ').append(Long.toHexString(x));
                w.println(sb.toString());
            }
        }
    }
}
