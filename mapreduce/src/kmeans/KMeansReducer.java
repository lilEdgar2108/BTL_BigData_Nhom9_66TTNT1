package kmeans;

import java.io.IOException;
import java.util.Locale;

import org.apache.hadoop.io.IntWritable;
import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapreduce.Reducer;

public class KMeansReducer extends Reducer<IntWritable, Text, IntWritable, Text> {

    private final Text outVal = new Text();

    @Override
    protected void reduce(IntWritable key, Iterable<Text> values, Context context)
            throws IOException, InterruptedException {
        double[] sums = null;
        long totalCount = 0L;

        for (Text val : values) {
            String line = val.toString().trim();
            if (line.isEmpty()) {
                continue;
            }
            String[] tokens = line.split(",");
            int dims = tokens.length - 1;
            if (sums == null) {
                sums = new double[dims];
            }
            for (int i = 0; i < dims; i++) {
                sums[i] += Double.parseDouble(tokens[i].trim());
            }
            totalCount += Long.parseLong(tokens[dims].trim());
        }

        if (sums != null && totalCount > 0L) {
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < sums.length; i++) {
                if (i > 0) {
                    sb.append(',');
                }
                double mean = sums[i] / totalCount;
                sb.append(String.format(Locale.US, "%.6f", mean));
            }
            sb.append('\t').append(totalCount);
            outVal.set(sb.toString());
            context.write(key, outVal);
        }
    }
}
