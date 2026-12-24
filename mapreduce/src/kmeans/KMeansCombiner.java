package kmeans;

import java.io.IOException;
import java.util.Locale;

import org.apache.hadoop.io.IntWritable;
import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapreduce.Reducer;

public class KMeansCombiner extends Reducer<IntWritable, Text, IntWritable, Text> {

    private final Text outVal = new Text();

    @Override
    protected void reduce(IntWritable key, Iterable<Text> values, Context context)
            throws IOException, InterruptedException {
        double[] sums = null;
        long count = 0L;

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
            count += Long.parseLong(tokens[dims].trim());
        }

        if (sums != null && count > 0L) {
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < sums.length; i++) {
                if (i > 0) {
                    sb.append(',');
                }
                sb.append(String.format(Locale.US, "%.10f", sums[i]));
            }
            sb.append(',').append(count);
            outVal.set(sb.toString());
            context.write(key, outVal);
        }
    }
}
