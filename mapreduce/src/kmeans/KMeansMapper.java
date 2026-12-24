package kmeans;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.fs.FSDataInputStream;
import org.apache.hadoop.fs.FileSystem;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.io.IntWritable;
import org.apache.hadoop.io.LongWritable;
import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapreduce.Mapper;

public class KMeansMapper extends Mapper<LongWritable, Text, IntWritable, Text> {

    public enum KMeansCounters {
        TOTAL_POINTS,
        SSE_SCALED
    }

    public static final double SSE_SCALE_FACTOR = 1_000_000.0;

    static class Centroid {
        final int id;
        final double[] coords;

        Centroid(int id, double[] coords) {
            this.id = id;
            this.coords = coords;
        }
    }

    private final List<Centroid> centroids = new ArrayList<>();
    private final IntWritable outKey = new IntWritable();
    private final Text outVal = new Text();

    static List<Centroid> loadCentroidsFromHdfs(Configuration conf, String centroidsPathStr) throws IOException {
        if (centroidsPathStr == null || centroidsPathStr.trim().isEmpty()) {
            throw new IllegalArgumentException("Missing configuration property: kmeans.centroids.path");
        }
        Path path = new Path(centroidsPathStr);
        FileSystem fs = FileSystem.get(conf);
        List<Centroid> list = new ArrayList<>();

        try (FSDataInputStream in = fs.open(path);
             BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            String line;
            while ((line = reader.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) {
                    continue;
                }
                String[] parts = line.split("\t");
                if (parts.length < 2) {
                    continue;
                }
                int id = Integer.parseInt(parts[0].trim());
                double[] coords = parseVector(parts[1].trim());
                list.add(new Centroid(id, coords));
            }
        }

        if (list.isEmpty()) {
            throw new IOException("No centroids loaded from HDFS path: " + centroidsPathStr);
        }
        return list;
    }

    static double[] parseVector(String csv) {
        String[] tokens = csv.split(",");
        double[] vec = new double[tokens.length];
        for (int i = 0; i < tokens.length; i++) {
            vec[i] = Double.parseDouble(tokens[i].trim());
        }
        return vec;
    }

    static double squaredDistance(double[] a, double[] b) {
        double sum = 0.0;
        for (int i = 0; i < a.length; i++) {
            double diff = a[i] - b[i];
            sum += diff * diff;
        }
        return sum;
    }

    @Override
    protected void setup(Context context) throws IOException {
        Configuration conf = context.getConfiguration();
        String centroidsPath = conf.get("kmeans.centroids.path");
        centroids.clear();
        centroids.addAll(loadCentroidsFromHdfs(conf, centroidsPath));
    }

    @Override
    protected void map(LongWritable key, Text value, Context context)
            throws IOException, InterruptedException {
        String line = value.toString().trim();
        if (line.isEmpty()) {
            return;
        }

        double[] point = parseVector(line);
        if (point.length != centroids.get(0).coords.length) {
            throw new IOException("Dimension mismatch for point: " + line
                    + " (expected " + centroids.get(0).coords.length + ", got " + point.length + ")");
        }

        int bestClusterId = centroids.get(0).id;
        double minDistSq = squaredDistance(point, centroids.get(0).coords);

        for (int i = 1; i < centroids.size(); i++) {
            Centroid c = centroids.get(i);
            double distSq = squaredDistance(point, c.coords);
            if (distSq < minDistSq) {
                minDistSq = distSq;
                bestClusterId = c.id;
            }
        }

        context.getCounter(KMeansCounters.TOTAL_POINTS).increment(1L);
        context.getCounter(KMeansCounters.SSE_SCALED).increment(Math.round(minDistSq * SSE_SCALE_FACTOR));

        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < point.length; i++) {
            if (i > 0) {
                sb.append(',');
            }
            sb.append(String.format(Locale.US, "%.6f", point[i]));
        }
        sb.append(",1");

        outKey.set(bestClusterId);
        outVal.set(sb.toString());
        context.write(outKey, outVal);
    }
}
